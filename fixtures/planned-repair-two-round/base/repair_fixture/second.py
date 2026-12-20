from urllib3.util.retry import Retry as Policy


timeout = 30


def policy():
    return Policy(total=5, backoff_factor=0.2, status_forcelist=[429],
                  method_whitelist=list(Policy.DEFAULT_METHOD_WHITELIST) + ["PATCH"])
