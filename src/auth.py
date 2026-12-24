import jwt

from db import settings

# One job: a login token in, the user's ID out. A bad token gets nothing.
# Supabase signs each token with a private key that only it has. It publishes the matching public key, which can check a
# signature but can't make one. So we can tell a real token from a fake without asking Supabase each time.

_keys = None


class BadToken(Exception):
    pass


def public_key(token):
    global _keys
    if _keys is None:            # fetched once, then remembered for a while
        address = f"{settings()['SUPABASE_URL'].rstrip('/')}/auth/v1/.well-known/jwks.json"
        _keys = jwt.PyJWKClient(address, headers={"User-Agent": "where-was-i/0.1"}, timeout=10)
    return _keys.get_signing_key_from_jwt(token).key


def user_from(token):
    try:
        said = jwt.decode(
            token, public_key(token),
            algorithms=["ES256"],                # the only signature we accept: the token can't choose a weaker one
            audience="authenticated",            # made for a logged-in user
            issuer=f"{settings()['SUPABASE_URL'].rstrip('/')}/auth/v1",      # made by our own Supabase project
            options={"require": ["exp", "sub"]}, leeway=30)
    except jwt.PyJWKClientConnectionError:
        raise                                    # we couldn't fetch the key: our problem, not a bad token
    except jwt.PyJWTError as error:
        raise BadToken(type(error).__name__) from None
    if said.get("is_anonymous"):
        raise BadToken("anonymous")
    return said["sub"]
