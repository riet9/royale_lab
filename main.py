from error_handling import WikifiedError

try:
    import signal
    import sys

    from loguru import logger
    from PyQt6.QtWidgets import QApplication

    from clashroyalebuildabot.actions import build_actions_from_card_names
    from clashroyalebuildabot.actions import DEFAULT_ACTION_CARD_NAMES
    from clashroyalebuildabot.gui.main_window import MainWindow
    from clashroyalebuildabot.gui.utils import load_config
    from clashroyalebuildabot.utils.logger import setup_logger
except Exception as e:
    raise WikifiedError("001", "Missing imports.") from e


def main():
    try:
        config = load_config()
        saved_deck = config.get("bot", {}).get("current_deck") or DEFAULT_ACTION_CARD_NAMES
        try:
            actions = build_actions_from_card_names(saved_deck)
        except ValueError as e:
            logger.warning(f"{e} Falling back to default deck.")
            actions = build_actions_from_card_names(DEFAULT_ACTION_CARD_NAMES)

        app = QApplication([])
        window = MainWindow(config, actions)
        setup_logger(window, config)

        window.show()
        sys.exit(app.exec())
    except WikifiedError:
        raise
    except Exception as e:
        logger.error(f"An error occurred in main loop: {e}")
        sys.exit(1)


if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    main()
