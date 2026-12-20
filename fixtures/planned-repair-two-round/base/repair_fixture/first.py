from urllib3.util import Retry


timeout = 15


def policy():
    return Retry(total=3, backoff_factor=0.1, status_forcelist=[503],
                 method_whitelist=list(Retry.DEFAULT_METHOD_WHITELIST) + ["POST"])
