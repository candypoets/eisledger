"""Reference-only integration client; no ledger data or database credentials sent."""
import hashlib
import json
import re
import urllib.error
import urllib.request
from urllib.parse import urlsplit


class ReferenceAllocationError(ValueError):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def reference_request_key(source_model, source_id, payload):
    data = json.dumps([source_model, source_id, payload], sort_keys=True,
                      separators=(',', ':'), default=str).encode()
    return hashlib.sha256(data).hexdigest()


def allocate_reference(url, token, prefix, request_key, *, opener=None):
    parts = urlsplit(url or '')
    if parts.scheme not in ('http', 'https') or not parts.netloc or parts.username or parts.password or not token:
        raise ReferenceAllocationError('Configure the internal shared eCDF allocator and tenant credential')
    request = urllib.request.Request(url.rstrip('/') + '/internal/ecdf/references',
        data=json.dumps({'prefix': prefix, 'request_key': request_key}).encode(),
        headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token})
    opener = opener or urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    try:
        with opener.open(request, timeout=5) as response:
            result = json.loads(response.read(4097))
        reference = result['reference']
        if (result.get('request_key') != request_key or not isinstance(reference, str)
                or not re.fullmatch(re.escape(prefix) + r'X\d{8}T\d{6}(?:0[1-9]|[1-9]\d)', reference)):
            raise ValueError('Invalid reservation response')
        return reference
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError, TypeError) as exc:
        # Do not leak credentials, URLs or server response bodies into tenant reports.
        raise ReferenceAllocationError('Shared eCDF reference allocation failed; retry this preparation. No local reference was allocated.') from None
