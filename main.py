import argparse
import sys
import signal
import logging
import requests
import sqlite3
from dataclasses import dataclass
from typing import Dict, List
import threading

shutdown_event = threading.Event()

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)


def signal_handler(signum, frame):
    """Handle shutdown signals gracefully"""
    shutdown_event.set()


signal.signal(signal.SIGTERM, signal_handler)
signal.signal(signal.SIGINT, signal_handler)


logger = logging.getLogger(__name__)


class SentAlertTracker:
    def __init__(self, path: str):
        self._conn = sqlite3.connect(path)

        self._conn.cursor().execute("""
            CREATE TABLE IF NOT EXISTS sent_alerts (
                alert_id TEXT PRIMARY KEY,
                sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        self._conn.commit()

    def close(self):
        self._conn.close()

    def set_alert_sent(self, alert_id: int):
        self._conn.cursor().execute(
            "INSERT OR REPLACE INTO sent_alerts (alert_id) VALUES (?);",
            (alert_id,),
        )

        self._conn.commit()

    def alert_in_db(self, alert_id: int):
        cursor = self._conn.cursor()

        cursor.execute(
            "SELECT COUNT(*) FROM sent_alerts WHERE alert_id = ?;", (alert_id,)
        )
        count = cursor.fetchone()[0]

        if count > 0:
            return True

        return False


@dataclass
class Alert:
    id: int
    title: str
    message: str
    url: str

    # FIXME: Better types exist for all of these
    start_on: int
    end_on: int
    version: str

    priority: str
    tags: List[str]

    def __init__(self, data: Dict[str, any]):
        self.id = int(data["id"])
        self.title = data["title"]
        self.message = data["message"]
        self.url = data["url"]
        self.start_on = int(data["startOn"])
        self.end_on = int(data["endOn"])
        self.version = data["version"]

        self.priority = "default"
        self.tags = []

        effect = data["effectTypeName"].lower().replace(" ", "_")
        if "no_service" in effect or "suspended" in effect:
            self.priority = "urgent"
        elif "detour" in effect or "modified" in effect:
            self.priority = "high"

        if self.priority == "urgent":
            self.tags.append("warning")
        elif self.priority == "high":
            self.tags.append("bus")

    def notification(self, topic) -> (Dict[str, any], str):
        """Returns the header for a notification request"""
        return {
            "Title": self.title,
            "Priority": self.priority,
            "Tags": ",".join(self.tags),
        }, self.message


class BlacksburgTransitApi:
    headers = {"Content-Type": "application/json"}

    params = {
        "option": "com_ajax",
        "module": "bt_map",
        "format": "json",
        "Itemid": "101",
        "method": "GetActiveAlerts",
    }

    api_url = "https://ridebt.org/index.php"

    def get_all_alerts(self):
        resp = requests.post(
            self.api_url,
            headers=self.headers,
            params=self.params,
        )

        json = resp.json()

        if not json["success"]:
            raise Exception

        alerts = []
        for data in json["data"]:
            alerts.append(Alert(data))

        return alerts


def notify(
    server: str,
    topic: str,
    alert: Alert,
    dry_run: bool = False,
    verbose: bool = False,
):
    if not dry_run:
        url = f"{server}/{topic}"
        if verbose:
            logger.info(f"URL: {url}")
        headers, message = alert.notification(topic)

        if verbose:
            logger.info(f"Headers: {headers}\nMessage: {message}")

        resp = requests.post(
            url,
            headers=headers,
            data=message.encode("utf-8"),
            timeout=10,
        )
        try:
            resp.raise_for_status()
        except requests.exceptions.HTTPError as e:
            logger.error(f"HTTP Error: {e}")
            logger.error(f"Response Status Code: {resp.status_code}")
            logger.error(f"Response Headers: {resp.headers}")
            logger.error(f"Response Body: {resp.text}")
            raise


def parse_args():
    parser = argparse.ArgumentParser(
        description="Monitor Blacksburg Transit alerts and send notifications"
    )

    parser.add_argument(
        "-s",
        "--server",
        type=str,
        default="https://ntfy.sh",
        help="ntfy server URL (default: https://ntfy.sh)",
    )

    parser.add_argument(
        "-t",
        "--topic",
        type=str,
        required=True,
        help="ntfy topic to publish to",
    )

    parser.add_argument(
        "-d",
        "--db",
        type=str,
        required=True,
        help="path to SQLite database file",
    )

    parser.add_argument(
        "-i",
        "--interval",
        type=int,
        help="polling interval in seconds (omit for single run)",
    )

    parser.add_argument(
        "--once",
        action="store_true",
        help="run once and exit (default behavior)",
    )

    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="enable verbose output",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="don't actually send notifications",
    )

    return parser.parse_args()


def send_alerts(
    server: str,
    topic: str,
    db: SentAlertTracker,
    api: BlacksburgTransitApi,
    dry_run: bool = False,
    verbose: bool = False,
) -> ():
    if verbose:
        logger.info("Getting all alerts from the BT API")

    alerts = api.get_all_alerts()

    for alert in alerts:
        if not db.alert_in_db(alert.id):
            if verbose:
                logger.info(f"Alert {alert.id} not in DB, notifying...")

            notify(server, "bt_alert_system_vt", alert)

            if verbose:
                logger.info(f"Putting alert {alert.id} in DB")

            db.set_alert_sent(alert.id)
        else:
            if verbose:
                logger.info("Alert already in DB. Skipping...")


def main():
    args = parse_args()
    if args.verbose:
        logger.info(f"Server: {args.server}")
        logger.info(f"Topic: {args.topic}")
        logger.info(f"SQLite db: {args.db}")
    if not args.interval:
        args.once = True
    if not args.once:
        logger.info(f"Interval: {args.interval}")

    try:
        db = SentAlertTracker(args.db)

        if args.verbose:
            logger.info("SQLite DB initialized")
    except Exception as e:
        logger.error(f"Error setting up SQLite DB: {e}")
        sys.exit(1)

    api = BlacksburgTransitApi()

    while not shutdown_event.is_set():
        send_alerts(
            args.server,
            args.topic,
            db,
            api,
            dry_run=args.dry_run,
            verbose=args.verbose,
        )

        if args.once:
            break
        else:
            if args.verbose:
                logger.info(f"sleeping for {args.interval} seconds")

            # Yes, technically this will make it wait slightly longer than the
            # interval since it waits for alerts to be sent, but this simplifies
            # it enough that I'm ok with that.
            if shutdown_event.wait(args.interval):
                break

    if args.verbose:
        logger.info("Shutting down. Goodbye")
    db.close()

    sys.exit(0)


if __name__ == "__main__":
    main()
