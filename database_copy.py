"""Copy a CafePOS SQLite database for installation or rollback without overwriting."""
import argparse

from database import copy_database_snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("destination")
    args = parser.parse_args()
    copy_database_snapshot(args.source, args.destination)
    print(f"Verified copy created: {args.destination}")


if __name__ == "__main__":
    main()
