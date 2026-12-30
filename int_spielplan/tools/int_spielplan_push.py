"""Send a web push message, encrypted with the helpers of Odoo's mail module.

mail's own push_to_end_point lets the push service drop a message after 60 seconds, which loses a reminder for a
phone that is switched off or asleep. Only for this the request is built here.
"""
from urllib.parse import urlsplit

from odoo.addons.mail.tools import jwt
from odoo.addons.mail.tools.web_push import _encrypt_payload

# the services of the browsers; a player hands in the address, so the server must not call just any address
PUSH_HOSTS = (".googleapis.com", ".push.services.mozilla.com", ".push.apple.com", ".notify.windows.com")
KEEP_SECONDS = 24 * 60 * 60


class SubscriptionGone(Exception):
    pass


def is_push_endpoint(endpoint):
    if not isinstance(endpoint, str) or len(endpoint) > 1000:
        return False
    url = urlsplit(endpoint)
    return url.scheme == "https" and url.netloc == url.hostname and url.hostname.endswith(PUSH_HOSTS)


def send_push(session, endpoint, keys, payload, private_key, public_key, contact):
    url = urlsplit(endpoint)
    token = jwt.sign(
        {"aud": f"{url.scheme}://{url.netloc}", "sub": contact}, private_key,
        ttl=12 * 60 * 60, algorithm=jwt.Algorithm.ES256,
    )
    response = session.post(
        endpoint,
        data=_encrypt_payload(payload.encode(), {"endpoint": endpoint, "keys": keys}),
        headers={
            "Authorization": f"vapid t={token}, k={public_key}",
            "Content-Encoding": "aes128gcm",
            "TTL": str(KEEP_SECONDS),
            "Urgency": "high",
        },
        timeout=5,
        allow_redirects=False,
    )
    if response.status_code in (404, 410):
        raise SubscriptionGone()
    response.raise_for_status()
