def get_wikified_error_message(error_code: str, reason: str) -> str:
    return (
        f"Error #E{str(error_code)}: {reason}. "
        "Check the log output above for more context.\n\n"
    )
