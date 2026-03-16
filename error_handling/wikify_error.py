def get_wikified_error_message(error_code: str, reason: str) -> str:
    err_str = f"\u26A0 Error #E{str(error_code)}: {reason}"
    err_str += " Check the log output above for more context.\n\n"
    return err_str


class WikifiedError(Exception):
    def __init__(self, error_code: str, reason: str):
        self.error_code = error_code
        self.reason = reason
        super().__init__(get_wikified_error_message(error_code, reason))
