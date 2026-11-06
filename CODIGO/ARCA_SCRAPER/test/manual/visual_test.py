from dotenv import load_dotenv

from app.main import run_scraper


def main() -> None:
    load_dotenv()
    run_scraper(headless=False)


if __name__ == "__main__":
    main()
