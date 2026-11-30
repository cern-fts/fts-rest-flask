from datetime import timedelta
import json

from fts3rest.tests import TestController


class TestJobInvalidSubmits(TestController):
    """
    Collection of invalid submissions. Intended to check if the
    job controller filters properly malformed and/or invalid requests.
    """

    def test_submit_malformed(self):
        """
        Submit a piece of data that is not well-formed json
        """
        self.setup_gridsite_environment()

        error = self.app.put(url="/jobs", params="thisXisXnotXjson", status=400).json

        self.assertEqual(error["status"], "400 Bad Request")
        self.assertTrue(error["message"].startswith("Badly formatted JSON request"))

    def test_submit_no_transfers(self):
        """
        Submit valid json data, but without actual transfers
        """
        self.setup_gridsite_environment()
        self.push_delegation()
        job = {"parameters": {}}

        error = self.app.put(url="/jobs", params=json.dumps(job), status=400).json

        self.assertEqual(error["status"], "400 Bad Request")
        self.assertEqual(error["message"], "No transfers operations specified")

    def test_no_protocol(self):
        """
        Submit a valid transfer, but with urls with no protocol
        """
        self.setup_gridsite_environment()
        self.push_delegation()

        job = {
            "files": [
                {
                    "sources": ["/etc/passwd"],
                    "destinations": ["/srv/pub"],
                }
            ]
        }

        error = self.app.post(
            url="/jobs",
            content_type="application/json",
            params=json.dumps(job),
            status=400,
        ).json

        self.assertEqual(error["status"], "400 Bad Request")
        self.assertEqual(
            error["message"],
            "Invalid value within the request: Missing scheme (/etc/passwd)",
        )

    def test_no_file(self):
        """
        Submit a valid transfer, but using file://
        """
        self.setup_gridsite_environment()
        self.push_delegation()

        job = {
            "files": [
                {
                    "sources": ["file:///etc/passwd"],
                    "destinations": ["file:///srv/pub"],
                }
            ]
        }

        error = self.app.post(
            url="/jobs",
            content_type="application/json",
            params=json.dumps(job),
            status=400,
        ).json

        self.assertEqual(error["status"], "400 Bad Request")
        self.assertEqual(
            error["message"],
            "Invalid value within the request: Can not transfer local files (file:///etc/passwd)",
        )

    def test_one_single_slash(self):
        """
        Well-formed json, but source url is malformed
        """
        self.setup_gridsite_environment()
        self.push_delegation()

        job = {
            "files": [
                {
                    "sources": ["gsiftp:/source.es:8446/file"],
                    "destinations": ["gsiftp://dest.ch:8446/file"],
                    "selection_strategy": "orderly",
                    "checksum": "adler32:1234",
                    "filesize": 1024,
                    "metadata": {"mykey": "myvalue"},
                }
            ],
            "params": {"overwrite": True, "verify_checksum": True},
        }

        error = self.app.post(
            url="/jobs",
            content_type="application/json",
            params=json.dumps(job),
            status=400,
        ).json

        self.assertEqual(error["status"], "400 Bad Request")
        self.assertEqual(
            error["message"],
            "Invalid value within the request: Missing host (gsiftp:/source.es:8446/file)",
        )

    def test_empty_path(self):
        """
        Well-formed json, but source path is missing
        """
        self.setup_gridsite_environment()
        self.push_delegation()

        job = {
            "files": [
                {
                    "sources": ["gsiftp://source.es:8446/"],
                    "destinations": ["gsiftp://dest.ch:8446/file"],
                    "selection_strategy": "orderly",
                    "checksum": "adler32:1234",
                    "filesize": 1024,
                    "metadata": {"mykey": "myvalue"},
                }
            ],
            "params": {"overwrite": True, "verify_checksum": True},
        }

        error = self.app.post(
            url="/jobs",
            content_type="application/json",
            params=json.dumps(job),
            status=400,
        ).json

        self.assertEqual(error["status"], "400 Bad Request")
        self.assertEqual(
            error["message"],
            "Invalid value within the request: Missing path (gsiftp://source.es:8446/)",
        )

    def test_submit_missing_surl(self):
        """
        Well-formed json, but files is missing
        """
        self.setup_gridsite_environment()
        self.push_delegation()
        job = {"transfers": [{"destinations": ["root://dest.ch/file"]}]}

        self.app.put(url="/jobs", params=json.dumps(job), status=400)

        job = {"transfers": [{"source": "root://source.es/file"}]}

        error = self.app.put(
            url="/jobs",
            content_type="application/json",
            params=json.dumps(job),
            status=400,
        ).json

        self.assertEqual(error["status"], "400 Bad Request")
        self.assertEqual(error["message"], "No transfers operations specified")

    def test_invalid_surl(self):
        """
        Well-formed json, but the urls are malformed
        """
        self.setup_gridsite_environment()
        self.push_delegation()
        job = {
            "files": [
                {
                    "sources": ["http: //source.es/file"],  # Note the space!
                    "destinations": ["http: //dest.ch/file"],
                    "selection_strategy": "orderly",
                    "checksum": "adler32:1234",
                    "filesize": 1024,
                    "metadata": {"mykey": "myvalue"},
                }
            ]
        }

        error = self.app.put(
            url="/jobs",
            content_type="application/json",
            params=json.dumps(job),
            status=400,
        ).json

        self.assertEqual(error["status"], "400 Bad Request")
        self.assertEqual(
            error["message"],
            "Invalid value within the request: Missing host (http:/// //source.es/file)",
        )

    def test_submit_no_creds(self):
        """
        Submission without valid credentials is forbidden
        """
        self.assertFalse("GRST_CRED_AURI_0" in self.app.environ_base)
        error = self.app.put(url="/jobs", params="thisXisXnotXjson", status=403).json

        self.assertEqual(error["status"], "403 Forbidden")

    def test_submit_no_delegation(self):
        """
        Submission with valid credentials, but without a delegated proxy,
        must request a delegation
        """
        self.setup_gridsite_environment()

        job = {
            "files": [
                {
                    "sources": ["root://source/file"],
                    "destinations": ["root://dest/file"],
                }
            ]
        }

        error = self.app.put(url="/jobs", params=json.dumps(job), status=419).json

        self.assertEqual(error["status"], "419 Authentication Timeout")
        self.assertEqual(
            error["message"],
            'No delegation found for "%s"' % TestController.TEST_USER_DN,
        )

    def test_submit_expired_credentials(self):
        """
        Submission with an expired proxy must request a delegation
        """
        self.setup_gridsite_environment()
        self.push_delegation(lifetime=timedelta(hours=-1))

        job = {
            "files": [
                {
                    "sources": ["root://source/file"],
                    "destinations": ["root://dest/file"],
                }
            ]
        }

        error = self.app.put(url="/jobs", params=json.dumps(job), status=419).json

        self.assertEqual(error["status"], "419 Authentication Timeout")
        self.assertEqual(error["message"][0:33], "The delegated credentials expired")

    def test_submit_almost_expired_credentials(self):
        """
        Submission with an proxy that expires in minutes
        """
        self.setup_gridsite_environment()
        self.push_delegation(lifetime=timedelta(minutes=30))

        job = {
            "files": [
                {
                    "sources": ["root://source/file"],
                    "destinations": ["root://dest/file"],
                }
            ]
        }

        error = self.app.put(url="/jobs", params=json.dumps(job), status=419).json

        self.assertEqual(error["status"], "419 Authentication Timeout")
        self.assertTrue(
            error["message"].startswith(
                "The delegated credentials has less than one hour left"
            )
        )

    def test_submit_missing_path(self):
        """
        Submit with a url that has no path
        """
        self.setup_gridsite_environment()
        self.push_delegation()

        job = {
            "files": [
                {
                    "sources": ["http://google.com"],
                    "destinations": ["root://dest/file"],
                }
            ]
        }

        error = self.app.put(url="/jobs", params=json.dumps(job), status=400).json

        self.assertEqual(error["status"], "400 Bad Request")
        self.assertEqual(
            error["message"],
            "Invalid value within the request: Missing path (http://google.com)",
        )

    def test_submit_no_files(self):
        """
        Submit with empty files
        """
        self.setup_gridsite_environment()
        self.push_delegation()

        job = {"files": []}

        error = self.app.put(url="/jobs", params=json.dumps(job), status=400).json

        self.assertEqual(error["status"], "400 Bad Request")
        self.assertEqual(error["message"], "No valid pairs available")

    def test_invalid_files(self):
        """
        Set something completely wrong in files
        """
        self.setup_gridsite_environment()
        self.push_delegation()

        job = {
            "files": 48,
        }

        error = self.app.put(url="/jobs", params=json.dumps(job), status=400).json

        self.assertEqual(error["status"], "400 Bad Request")
        self.assertEqual(error["message"][0:17], "Malformed request")

    def test_invalid_protocol_params(self):
        """
        Submit a transfer specifying some invalid protocol parameters
        """
        self.setup_gridsite_environment()
        self.push_delegation()

        job = {
            "files": [
                {
                    "sources": ["http://source.es:8446/file"],
                    "destinations": ["root://dest.ch:8447/file"],
                    "selection_strategy": "orderly",
                    "checksum": "adler32:1234",
                    "filesize": 1024,
                    "metadata": {"mykey": "myvalue"},
                }
            ],
            "params": {
                "overwrite": True,
                "verify_checksum": True,
                "timeout": "this-is-a-string",
                "nostreams": 42,
                "buffer_size": 1025,
                "strict_copy": True,
            },
        }
        error = self.app.post(
            url="/jobs",
            content_type="application/json",
            params=json.dumps(job),
            status=400,
        ).json

        self.assertEqual(error["status"], "400 Bad Request")
        self.assertEqual(error["message"][0:32], "Invalid value within the request")

        job["params"]["timeout"] = 0
        job["params"]["nostreams"] = "another-string"
        self.app.post(
            url="/jobs",
            content_type="application/json",
            params=json.dumps(job),
            status=400,
        )

        job["params"]["nostreams"] = 4
        job["params"]["buffer_size"] = "and-yet-another-string"

        self.app.post(
            url="/jobs",
            content_type="application/json",
            params=json.dumps(job),
            status=400,
        )

    def test_submit_reuse_different_hosts(self):
        """
        Submit a reuse job with different hosts in the surls
        Regression for FTS-291
        """
        self.setup_gridsite_environment()
        self.push_delegation()

        job = {
            "files": [
                {
                    "sources": ["root://source.es/file"],
                    "destinations": ["root://dest.ch/file"],
                },
                {
                    "sources": ["root://somewhere.else.fr/file"],
                    "destinations": ["root://dest.ch/file"],
                },
            ],
            "params": {"overwrite": True, "verify_checksum": True, "reuse": True},
        }

        self.app.put(
            url="/jobs",
            content_type="application/json",
            params=json.dumps(job),
            status=400,
        )

    def _submit_injection(
        self, source, destination, checksum="adler32:1234", metadata=None, params=None
    ):
        self.setup_gridsite_environment()
        self.push_delegation()
        job = {
            "files": [
                {
                    "sources": [source],
                    "destinations": [destination],
                    "checksum": checksum,
                }
            ]
        }
        if metadata is not None:
            job["files"][0]["metadata"] = metadata
        if params is not None:
            job["params"] = params
        return self.app.post(
            url="/jobs",
            content_type="application/json",
            params=json.dumps(job),
            status=400,
        ).json

    def _assert_injection_refused(self, error, name_hint, msg=None):
        self.assertEqual(error["status"], "400 Bad Request")
        self.assertTrue(
            error["message"].startswith(
                "Invalid value within the request: %s must not contain" % name_hint
            ),
            msg=msg,
        )

    def test_source_with_space(self):
        """
        A space in the source URL would inject fts_url_copy options (FTS-2652)
        """
        error = self._submit_injection(
            "https://source.es/file --logDir /tmp/injected", "https://dest.ch/file"
        )
        self._assert_injection_refused(error, "Source URL")

    def test_destination_with_space(self):
        """
        A space in the destination URL would inject fts_url_copy options (FTS-2652)
        """
        error = self._submit_injection(
            "https://source.es/file", "https://dest.ch/file --logDir /tmp/injected"
        )
        self._assert_injection_refused(error, "Destination URL")

    def test_checksum_with_space(self):
        """
        A space in the checksum would inject fts_url_copy options (FTS-2652)
        """
        error = self._submit_injection(
            "https://source.es/file",
            "https://dest.ch/file",
            checksum="adler32:1234 --logDir /tmp/injected",
        )
        self._assert_injection_refused(error, "Checksum")

    def test_url_with_control_characters(self):
        """
        Tabs, newlines and other control characters are refused as well,
        even though urlparse() would silently drop some of them
        """
        for char in ["\t", "\n", "\r", "\x00", "\x0b"]:
            error = self._submit_injection(
                "https://source.es/file%s--logDir" % char, "https://dest.ch/file"
            )
            self._assert_injection_refused(error, "Source URL", msg=repr(char))

    def test_issuer_metadata_with_space(self):
        """
        The issuers in the file metadata are passed to fts_url_copy (FTS-2652)
        """
        for issuer_key in ["source-issuer", "dest-issuer"]:
            error = self._submit_injection(
                "https://source.es/file",
                "https://dest.ch/file",
                metadata={issuer_key: "https://iam.ch/ --logDir /tmp/injected"},
            )
            self._assert_injection_refused(
                error, "File metadata '%s'" % issuer_key, msg=issuer_key
            )

    def test_spacetoken_with_space(self):
        """
        The space tokens are passed to fts_url_copy (FTS-2652)
        """
        for param, name_hint in [
            ("source_spacetoken", "Source space token"),
            ("destination_spacetoken", "Destination space token"),
        ]:
            error = self._submit_injection(
                "https://source.es/file",
                "https://dest.ch/file",
                params={param: "TOKEN --logDir /tmp/injected"},
            )
            self._assert_injection_refused(error, name_hint, msg=param)

    def _submit_activity(self, activity):
        self.setup_gridsite_environment()
        self.push_delegation()
        job = {
            "files": [
                {
                    "sources": ["https://source.es/file"],
                    "destinations": ["https://dest.ch/file"],
                    "activity": activity,
                }
            ]
        }
        return self.app.post(
            url="/jobs",
            content_type="application/json",
            params=json.dumps(job),
            status=400,
        ).json

    def test_activity_with_option(self):
        """
        Words starting with "-" in the activity would inject
        fts_url_copy options (FTS-2652)
        """
        for activity in [
            "User Subscriptions --oauth-file /etc/hosts",
            "-x",
            "Production -v",
        ]:
            error = self._submit_activity(activity)
            self.assertEqual(error["status"], "400 Bad Request")
            self.assertTrue(
                error["message"].startswith(
                    "Invalid value within the request: "
                    'Activity must not contain words starting with "-"'
                ),
                msg=repr(activity),
            )

    def test_activity_with_control_characters(self):
        """
        Tabs, newlines and other control characters are refused in the activity
        """
        for char in ["\t", "\n", "\r", "\x00", "\x0b"]:
            error = self._submit_activity("User%sSubscriptions" % char)
            self.assertEqual(error["status"], "400 Bad Request")
            self.assertTrue(
                error["message"].startswith(
                    "Invalid value within the request: "
                    "Activity must not contain control characters"
                ),
                msg=repr(char),
            )
