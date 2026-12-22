import argparse
import json
import re

from . import report
from .data import AGENTS
from .run import run


def main():
    parser = argparse.ArgumentParser(prog="vtb")
    commands = parser.add_subparsers(dest="command", required=True)

    p = commands.add_parser("run", help="send the cases to a model")
    p.add_argument("--model", required=True)
    p.add_argument("--base-url", required=True, help="server root, for example http://localhost:8000/v1")
    p.add_argument("--tries", type=int, default=1)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--agent", choices=AGENTS, metavar="NAME", help="only this agent, for example clinic")
    p.add_argument("--extra", type=json.loads, help='more request fields as JSON, for example \'{"temperature": 0}\'')
    p.add_argument("--out", help="default: results/<model>.jsonl")

    p = commands.add_parser("score", help="grade a results file")
    p.add_argument("results")
    p.add_argument("--failures", action="store_true", help="list every failed turn and why")

    p = commands.add_parser("compare", help="difference between two results files")
    p.add_argument("a")
    p.add_argument("b")

    args = parser.parse_args()
    if args.command == "run":
        out = args.out or f"results/{re.sub(r'[^A-Za-z0-9.]+', '-', args.model)}.jsonl"
        try:
            run(args.model, args.base_url, out, args.tries, args.workers, args.extra, args.agent)
        except (RuntimeError, OSError) as e:
            raise SystemExit(f"stopped: {e}\nThe answers so far are in {out}. Run the same command to go on.") from None
        report.score(out)
    elif args.command == "score":
        report.score(args.results, args.failures)
    else:
        report.compare(args.a, args.b)


if __name__ == "__main__":
    main()
