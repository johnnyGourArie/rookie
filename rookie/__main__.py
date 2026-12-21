"""python -m rookie <command>. Run with --help for the list."""
from __future__ import annotations

import argparse
import json

from . import config, console, gate, models, skills
from .loop import GREETING, Call
from .tools import Account
from .trace import Trace


def customers() -> list[dict]:
    return json.loads((config.WORLD_DIR / "customers.json").read_text(encoding="utf-8"))


def find_customer(phone: str) -> dict:
    for record in customers():
        if record["phone"] == phone:
            return record
    raise SystemExit(f"No customer with number {phone}. See world/customers.json.")


def terminal_approver(action: str, args: dict, skill: str) -> bool:
    question = f"\n  Rookie asks: may I {console.describe(action, args)}? [y/N] "
    return input(console.yellow(question)).strip().lower().startswith("y")


def cmd_chat(args) -> None:
    settings = config.load(args.provider, args.model)
    record = find_customer(args.customer)
    policy = gate.Policy()
    ledger = gate.Ledger(policy)
    path = config.state_dir() / "traces" / f"{Trace().id}.jsonl"
    trace = Trace(path, lambda e: console.show(e, caller=False, detail=not args.quiet))
    call = Call(models.load(settings), Account(record), gate.Gate(policy, ledger, terminal_approver),
                trace, config.SKILLS_DIR, settings)
    print(console.dim(f"You are {record['name']}. Your ID ends {record['id_last4']}. "
                      "Say 'bye' to hang up."))
    if all(ledger.level(s) == "watch" for s in policy.skills()):
        print(console.dim("Every skill is still at 'watch', so Rookie cannot change anything yet.\n"
                          "As the trainer you can allow it: python -m rookie levels set all ask_first"))
    print(f"\n{console.bold(console.green('Rookie:'))} {GREETING}")
    while not call.over:
        try:
            text = input(console.bold("You: ")).strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text:
            continue
        call.hear(text)
        if text.lower().rstrip(".!") in ("bye", "goodbye") or text.lower().endswith("bye."):
            break
    account = call.account
    cost = f"${trace.cost:.4f}" if trace.cost_known else "not priced"
    print(console.dim(f"\nAccount changes: {account.actions or 'none'} | call reason: "
                      f"{account.reason or 'not logged'} | cost: {cost} | log: {path}"))


def cmd_levels(args) -> None:
    policy = gate.Policy()
    ledger = gate.Ledger(policy)
    if args.change:
        if len(args.change) != 3 or args.change[0] != "set":
            raise SystemExit("Usage: python -m rookie levels set <skill|all> <level>")
        _, skill, level = args.change
        for name in policy.skills() if skill == "all" else [skill]:
            if name not in policy.skills():
                raise SystemExit(f"Skills with actions: {', '.join(policy.skills())}")
            ledger.set(name, level)
    for name in policy.skills():
        streak = ledger.data[name]["streak"]
        bound = f", at least {gate.lower_bound(streak):.0%} reliable" if streak else ""
        print(f"{name:12} {ledger.level(name):10} {streak} clean calls in a row{bound}")


def cmd_reset(args) -> None:
    skills.copy_folder(config.DAY_ONE_DIR, config.SKILLS_DIR)
    for name in ("levels.json", "findings.json", "answers.json"):
        (config.state_dir() / name).unlink(missing_ok=True)
    print("Rookie is back to its first day: handbook skills only, every level at 'watch'.")


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--provider", choices=list(config.DEFAULT_MODELS),
                        help="anthropic (default), openai, or standin (scripted, for tests)")
    common.add_argument("--model", help="model name, if not the provider's default")

    parser = argparse.ArgumentParser(prog="python -m rookie", description="Rookie, a new phone agent.")
    sub = parser.add_subparsers(dest="command", required=True)

    chat = sub.add_parser("chat", parents=[common], help="call Rookie by typing")
    chat.add_argument("--customer", default="050-000-0001", help="the number you are calling from")
    chat.add_argument("--quiet", action="store_true", help="show only the conversation")
    chat.set_defaults(run=cmd_chat)

    levels = sub.add_parser("levels", help="show or set what each skill may do")
    levels.add_argument("change", nargs="*", help="set <skill|all> <watch|suggest|ask_first|alone>")
    levels.set_defaults(run=cmd_levels)

    reset = sub.add_parser("reset", help="forget everything learned")
    reset.set_defaults(run=cmd_reset)
    return parser


def main(argv=None) -> None:
    args = build_parser().parse_args(argv)
    try:
        args.run(args)
    except models.ModelError as error:
        raise SystemExit(str(error))


if __name__ == "__main__":
    main()
