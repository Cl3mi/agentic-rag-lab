"""Seed all synthetic data: generated files, GreenMail mailbox, Mattermost."""
from __future__ import annotations

import argparse
import logging

from kmu_rag.settings import get_settings
from seed.chat import seed_chat
from seed.mail import seed_mail
from seed.make_data import ensure_all


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Seed the synthetic Electric Inc. data")
    parser.add_argument("--reset", action="store_true", help="wipe seeded content first")
    parser.add_argument("--only", choices=["data", "mail", "chat"], help="seed only one part")
    args = parser.parse_args()
    s = get_settings()
    if args.only in (None, "data"):
        ensure_all(s.data_dir, reset=args.reset)
        print("data: Homeoffice_Richtlinie.pdf + product_sales ok")
    if args.only in (None, "mail"):
        print(f"mail: {seed_mail(s, reset=args.reset)} message(s) appended")
    if args.only in (None, "chat"):
        print(f"chat: {seed_chat(s, reset=args.reset)} post(s) created")


if __name__ == "__main__":
    main()
