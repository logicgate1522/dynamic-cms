"""The only outbound connection: four fixed paths on our own Django. Tool input never becomes part of the address."""
import re
from urllib.parse import urlsplit

import httpx


class BackendError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


class Backend:
    def __init__(self, config, transport=None):
        self.config = config
        self.client = httpx.AsyncClient(
            base_url=config.django_url + '/api/mcp/v1/', timeout=httpx.Timeout(config.timeout, connect=5), follow_redirects=False, trust_env=False,
            transport=transport, limits=httpx.Limits(max_connections=20, max_keepalive_connections=5),
            # Django knows the site by its public name and must see the original request as HTTPS.
            headers={'Authorization': f'Bearer {config.service_token}', 'Host': urlsplit(config.issuer_url).netloc, 'X-Forwarded-Proto': urlsplit(config.issuer_url).scheme})

    async def _post(self, path, body):
        # No automatic retry: a lost answer does not mean the action did not happen.
        try:
            r = await self.client.post(path, json=body)
        except httpx.TimeoutException:
            raise BackendError('outcome_unknown', 'The website took too long to answer. The action may have happened: check before trying again.') from None
        except httpx.HTTPError:
            raise BackendError('external_service_unavailable', 'The website could not be reached. Try again shortly.') from None
        if r.status_code == 403:
            raise BackendError('authentication_required', 'This connection has ended. Reconnect and try again.')
        if r.status_code != 200:
            raise BackendError('external_service_unavailable', 'The website could not answer. Try again shortly.')
        return r.json()

    async def introspect(self, token):
        return await self._post('introspect/', {'token': token})

    async def catalogue(self, token, listed=False):
        """`listed`: the app itself asked for the list; Django notes it, so staff can see which app knows which tools."""
        return await self._post('catalogue/', {'token': token, 'listed': listed})

    async def run(self, token, tool, arguments):
        if not re.fullmatch(r'[a-z][a-z0-9_]{2,63}', tool):
            raise BackendError('not_found', 'There is no such tool.')
        grant = await self._post('delegate/', {'token': token, 'tool': tool, 'arguments': arguments})
        return await self._post(f'tools/{tool}/', {'arguments': arguments, 'assertion': grant['assertion']})

    async def reachable(self):
        try:
            return (await self._post('introspect/', {'token': 'health'})).get('active') is False
        except BackendError:
            return False
