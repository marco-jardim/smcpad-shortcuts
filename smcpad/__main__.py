"""Command line: python -m smcpad <command>."""
import argparse
import json
import sys


def monitor():
    from multiprocessing.connection import Client

    from . import config
    try:
        client = Client(config.PIPE, "AF_PIPE")
    except OSError:
        raise SystemExit('The service is not running. Start it with "smcpad start".')
    print("Press pads, turn knobs or press buttons. Shortcuts are paused. Ctrl+C to stop.",
          flush=True)
    with client:
        client.send_bytes(json.dumps({"pause": True}).encode())
        try:
            while True:
                if client.poll(0.5):
                    section, name, value = json.loads(client.recv_bytes())
                    print(f"[{section}] {name}" + ("" if value is None else f"  value {value}"),
                          flush=True)
        except (EOFError, OSError):
            raise SystemExit("The service ended.")
        except KeyboardInterrupt:
            pass


def main():
    parser = argparse.ArgumentParser(prog="smcpad", description="SMC-PAD shortcuts for Windows")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (
            ("map", "open the mapping window"),
            ("monitor", "print what each control sends"),
            ("install", "start at sign-in and keep running"),
            ("uninstall", "remove the scheduled task"),
            ("start", "start the installed service"),
            ("stop", "stop the installed service until the next start"),
            ("status", "show whether it is installed and running"),
            ("supervise", "run and restart on failure (used by the scheduled task)")):
        commands.add_parser(name, help=text)
    run = commands.add_parser("run", help="run in this terminal, without the supervisor")
    run.add_argument("--parent", type=int, help=argparse.SUPPRESS)
    options = parser.parse_args()

    if options.command == "run":
        from . import service
        code = service.run(options.parent)
        if code == service.ALREADY_RUNNING and sys.stderr:
            print('Already running. Use "smcpad stop" first.', file=sys.stderr)
        sys.exit(code)
    elif options.command == "supervise":
        from . import supervisor
        sys.exit(supervisor.run())
    elif options.command == "map":
        from . import mapper
        mapper.main()
    elif options.command == "monitor":
        monitor()
    elif options.command == "status":
        from . import config, service, task
        print(f"Scheduled task: {task.state()}")
        print(f"Service: {'running' if service.is_running() else 'not running'}")
        print(f"Settings: {config.PATH}")
    else:
        from . import task
        print(getattr(task, options.command)())


if __name__ == "__main__":
    main()
