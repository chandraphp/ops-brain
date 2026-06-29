from __future__ import annotations

import sys


def main() -> None:
    from .app import OpsApp

    app = OpsApp()   # loads config from env, defaults to mock mode

    if len(sys.argv) > 1:
        question = " ".join(sys.argv[1:])
    else:
        question = "What errors occurred in the last hour and what is the likely root cause?"

    print(app.ask(question))


if __name__ == "__main__":
    main()
