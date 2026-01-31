# bt-alerts

A daemon that uses the Blacksburg Transit API to notify of any alerts that
Blacksburg Transit sends out.

## Setup

This program is intended to be a systemd daemon. If you want to set it up, you
will need to know how to set up a systemd service.
[Here is a good guide](https://linuxhandbook.com/create-systemd-services/).
There is a template `bt-alerts.service` provided, although you **will** need to
change things to match your system.

`bt-alerts` is set up to use [uv](https://github.com/astral-sh/uv), but there is only one
direct dependency, `requests`, so if you don't want to use `uv`, you probably
won't have a tough time if you know what you're doing.

You will also need to set up a ntfy topic. See
[their website](https://docs.ntfy.sh/) for more info.

## Usage

If you use this from the CLI, you can do the following:

```bash
uv run main.py --help
# Run with an interval of 600 seconds (10 minutes)
uv run main.py --t MY_NTFY_TOPIC --db MY_SQLITE_DB --interval 600
```

## LLM Usage Notice

I used to LLMs to prototype and develop this, and to fill in my python knowledge
gaps. I used both Claude Sonnet 4.5 and Kimi-K2-Thinking, although it is not
entirely LLM-written.

## Acknowledgements

I used an example given by [Soham Gandhi](https://github.com/Sgandhi10) in his
[VTHacks11 repo](https://github.com/Sgandhi10/VTHacks11) as a reference for using the
Blacksburg Transit API.

## License
[Apache 2.0](https://choosealicense.com/licenses/apache-2.0/)
