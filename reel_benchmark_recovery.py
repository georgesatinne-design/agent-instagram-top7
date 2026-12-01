"""Retry transient read failures only. Do not retry denied or unlicensed content."""
import requests,time
def get_with_retry(call,*,sleep=time.sleep):
    for i in range(3):
        try:return call()
        except (requests.Timeout,requests.ConnectionError):
            if i==2:raise
        except requests.HTTPError as exc:
            code=exc.response.status_code if exc.response is not None else None
            if code not in (429,500,502,503,504) or i==2:raise
            retry=exc.response.headers.get('Retry-After','')
            if retry.isdigit() and int(retry)>30:raise
            if retry.isdigit():sleep(int(retry));continue
        sleep(2**i)
