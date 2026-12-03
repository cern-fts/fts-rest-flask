import unittest
from unittest import mock

import jwt

from fts3rest.lib.openidconnect import OIDCmanager

# Keycloak (e.g.: EGI Check-in) publishes its issuer without a trailing slash
KEYCLOAK_ISSUER = "https://aai.example.org/auth/realms/test"
# INDIGO IAM publishes its issuer with a trailing slash
IAM_ISSUER = "https://iam.example.org/"


def _token(issuer):
    return jwt.encode({"iss": issuer, "sub": "user"}, "secret", algorithm="HS256")


KEY = mock.MagicMock(kid="kid", alg="RS256")


def _client(issuer):
    client = mock.MagicMock()
    client.provider_info = {"issuer": issuer, "introspection_endpoint": "/introspect"}
    client.keyjar.get_issuer_keys.return_value = [KEY]
    return client


class TestOIDCmanagerIssuerMatching(unittest.TestCase):
    """
    The token issuer is always normalized with a trailing slash by get_token_issuer(),
    whereas clients are registered under the issuer published by the provider.
    Both must match regardless of the trailing slash.
    """

    def setUp(self):
        self.oidc_manager = OIDCmanager()
        self.oidc_manager.clients = {
            KEYCLOAK_ISSUER: _client(KEYCLOAK_ISSUER),
            IAM_ISSUER: _client(IAM_ISSUER),
        }

    def test_get_token_issuer_adds_trailing_slash(self):
        self.assertEqual(
            self.oidc_manager.get_token_issuer(_token(KEYCLOAK_ISSUER)),
            KEYCLOAK_ISSUER + "/",
        )
        self.assertEqual(
            self.oidc_manager.get_token_issuer(_token(IAM_ISSUER)), IAM_ISSUER
        )

    def test_token_issuer_supported_without_trailing_slash(self):
        self.assertTrue(
            self.oidc_manager.token_issuer_supported(_token(KEYCLOAK_ISSUER))
        )

    def test_token_issuer_supported_with_trailing_slash(self):
        self.assertTrue(self.oidc_manager.token_issuer_supported(_token(IAM_ISSUER)))
        self.assertTrue(
            self.oidc_manager.token_issuer_supported(_token(KEYCLOAK_ISSUER + "/"))
        )

    def test_token_issuer_not_supported(self):
        self.assertFalse(
            self.oidc_manager.token_issuer_supported(
                _token("https://unknown.example.org/")
            )
        )
        self.assertFalse(
            self.oidc_manager.token_issuer_supported(_token(KEYCLOAK_ISSUER + "/other"))
        )

    def test_filter_provider_keys_uses_registered_issuer(self):
        client = self.oidc_manager.clients[KEYCLOAK_ISSUER]
        keys = self.oidc_manager.filter_provider_keys(KEYCLOAK_ISSUER + "/", "kid")
        self.assertEqual(keys, [KEY])
        # The keyjar is indexed by the issuer as published by the provider
        client.keyjar.get_issuer_keys.assert_called_once_with(KEYCLOAK_ISSUER)

    def test_filter_provider_keys_unknown_issuer(self):
        with self.assertRaises(ValueError):
            self.oidc_manager.filter_provider_keys("https://unknown.example.org/")

    def test_introspect_without_trailing_slash(self):
        client = self.oidc_manager.clients[KEYCLOAK_ISSUER]
        client.do_any.return_value = {"active": True}
        response = self.oidc_manager.introspect(KEYCLOAK_ISSUER + "/", "token")
        self.assertEqual(response, {"active": True})
        client.do_any.assert_called_once()

    def test_introspect_unknown_issuer(self):
        with self.assertRaises(ValueError):
            self.oidc_manager.introspect("https://unknown.example.org/", "token")
