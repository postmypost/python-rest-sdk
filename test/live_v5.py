"""Opt-in lifecycle test for the disposable Go API fixture."""
import os
import unittest
from functools import partial
from uuid import uuid4

from postmypost_rest_sdk import v5


@unittest.skipUnless(os.getenv("POSTMYPOST_V5_SMOKE_URL"), "Set the local v5 smoke URL")
class V5LiveTest(unittest.TestCase):
    def test_local_project_lifecycle(self):
        host = os.environ["POSTMYPOST_V5_SMOKE_URL"]
        self.assertRegex(host, r"^http://127\.0\.0\.1:[1-9][0-9]{0,4}/v5\Z")
        self.assertTrue(os.getenv("API_TOKEN") == "local-user-1", "Use the local fixture token")
        config = v5.Configuration(host=host, access_token=os.environ["API_TOKEN"], proxy="", retries=0)
        with v5.ApiClient(config) as client:
            pool = client.rest_client.pool_manager
            pool.request = partial(pool.request, redirect=False)
            zones = v5.TimezonesApi(client).get_timezones_with_http_info(id=302)
            self.assertEqual(zones.data.data[0].utc_offset, 5.75)
            self.assertTrue({k.lower(): v for k, v in zones.headers.items()}["x-request-id"])

            projects = v5.ProjectsApi(client)
            key = uuid4().hex
            body = v5.CreateProjectRequest(name="PythonSDK" + key[:8], timezone_id=zones.data.data[0].id)
            ids = set()
            try:
                for _ in range(2):
                    created = projects.create_project(create_project_request=body, idempotency_key=key)
                    self.assertEqual(created.name, body.name)
                    ids.add(created.id)
                self.assertEqual(len(ids), 1)
                project_id = next(iter(ids))
                page = projects.get_projects_with_http_info(id=project_id)
                order = {k.lower(): v for k, v in page.headers.items()}["x-order-version"]
                self.assertRegex(order, r"^[a-fA-F0-9]{64}$")
                self.assertIsInstance(page.data.data[0], v5.ProjectSummary)
                detail = projects.get_project_with_http_info(id=project_id)
                etag = {k.lower(): v for k, v in detail.headers.items()}["etag"]
                self.assertRegex(etag, r'^".+"$')
                changed = projects.update_project_with_http_info(
                    id=project_id, update_project_request=v5.UpdateProjectRequest(color=7), if_match=etag,
                )
                self.assertEqual(changed.data.color, 7)
                self.assertNotEqual({k.lower(): v for k, v in changed.headers.items()}["etag"], etag)
                with self.assertRaises(v5.ApiException) as conflict:
                    projects.update_project(id=project_id, update_project_request=v5.UpdateProjectRequest(color=8),
                                            if_match=etag)
                self.assertEqual(conflict.exception.status, 412)
                self.assertEqual(conflict.exception.data.code, "precondition_failed")
                with self.assertRaises(v5.ApiException) as invalid:
                    projects.update_project(
                        id=project_id, accept_language="ru",
                        update_project_request=v5.UpdateProjectRequest(
                            settings=v5.ProjectSettingsPatch(hashtag_min=3, hashtag_max=2),
                        ),
                    )
                self.assertEqual(invalid.exception.status, 422)
                self.assertEqual(invalid.exception.data.code, "validation_failed")
                self.assertEqual(invalid.exception.data.errors[0].to_dict()["field"], "settings.hashtag_max")
            finally:
                for project_id in ids:
                    projects.delete_project(id=project_id)
            self.assertEqual(projects.get_projects(name=body.name).data, [])
