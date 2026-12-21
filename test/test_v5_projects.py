import json
import unittest
from unittest.mock import patch
from io import BytesIO
from urllib.parse import unquote

from urllib3 import HTTPResponse

from postmypost_rest_sdk import ProjectsApi, v5


class ProjectsPreviewTest(unittest.TestCase):
    def test_partial_update_preserves_omitted_avatar(self):
        self.assertEqual(v5.UpdateProjectRequest.from_dict({"color": 0}).to_dict(), {"color": 0})
        self.assertEqual(v5.UpdateProjectRequest.from_json('{"avatar_file_id":null}').to_dict(),
                         {"avatar_file_id": None})

    def test_create_and_list(self):
        self.assertIsNot(v5.ProjectsApi, ProjectsApi)
        host = "http://127.0.0.1:18090/v5"
        config = v5.Configuration(host=host, access_token="local-test")
        body = {"name": "Preview", "timezone_id": 528}
        project = {"id": 1, **body, "color": 0, "avatar_file_id": None, "status": 1,
                   "position": 0, "owner_id": 1, "access_id": 1, "access_type": 1}
        settings = {"publication_time": "12:30:00", "substitute_hashtag_publication": 0,
                    "substitute_hashtag_comment": 0, "hashtag_random": 0,
                    "substitute_location_rule": 0, "hashtag_min": None, "hashtag_max": None}
        pagination = {"next": "next.cursor", "previous": None}

        with v5.ApiClient(config) as client, patch.object(client.rest_client.pool_manager, "request") as send:
            api = v5.ProjectsApi(client)
            send.side_effect = [
                HTTPResponse(status=201, body=json.dumps(project).encode()),
                HTTPResponse(status=200, body=json.dumps({"data": [project], "pagination": pagination}).encode()),
                HTTPResponse(status=200, body=json.dumps(project).encode()),
                HTTPResponse(status=200, body=json.dumps(project).encode()),
                HTTPResponse(status=200, body=json.dumps(settings).encode()),
            ]
            created = api.create_project(v5.CreateProjectRequest(**body))
            result = api.get_projects(sort="name:asc,id:desc", limit=10)

            api.update_project(1, v5.UpdateProjectRequest(color=0))
            api.update_project(1, v5.UpdateProjectRequest(avatar_file_id=None))
            saved = api.update_project_settings(1, v5.ProjectSettings(**settings))

        create, listing, edit, clear, save = send.call_args_list
        self.assertEqual(create.args, ("POST", host + "/projects"))
        self.assertEqual(json.loads(create.kwargs["body"]), body)
        self.assertEqual(unquote(listing.args[1]), host + "/projects?sort=name:asc,id:desc&limit=10")
        self.assertEqual(edit.args, ("PATCH", host + "/projects/1"))
        self.assertEqual(json.loads(edit.kwargs["body"]), {"color": 0})
        self.assertEqual(json.loads(clear.kwargs["body"]), {"avatar_file_id": None})
        self.assertEqual(save.args, ("PUT", host + "/projects/1/settings"))
        self.assertEqual(json.loads(save.kwargs["body"]), settings)
        self.assertEqual(saved.to_dict(), settings)
        for request in send.call_args_list:
            self.assertEqual(request.kwargs["headers"]["Authorization"], "Bearer local-test")
        self.assertEqual(created.to_dict(), project)
        self.assertEqual(result.data, [created])
        self.assertEqual(result.pagination.to_dict(), pagination)

    def test_project_members_and_standalone_cursors(self):
        host = "http://127.0.0.1:18090/v5"
        config = v5.Configuration(host=host, access_token="local-test")
        member = {"project_id": 12, "id": 1, "user_id": 2, "name": "User 2",
                  "access_type": 2, "user_type": 1, "rule_names": ["postProjectPublicationIndex"]}
        pagination = {"next": "next.cursor", "previous": "prev.cursor"}
        with v5.ApiClient(config) as client, patch.object(client.rest_client.pool_manager, "request") as send:
            api = v5.ProjectsApi(client)
            send.side_effect = [
                HTTPResponse(status=200, body=json.dumps({"data": data, "pagination": pagination}).encode())
                for data in ([member], [], [], [], [])
            ] + [HTTPResponse(status=204, body=BytesIO())]
            page = api.get_project_members(12, limit=10)
            self.assertEqual(page.data[0].project_id, 12)
            api.get_project_members(12, before=page.pagination.next)
            api.get_project_members(12, after=page.pagination.previous)
            api.get_projects(before="next.cursor")
            api.get_projects(after="prev.cursor")
            api.remove_project_member(12, 2)
        self.assertEqual(send.call_args.args[0], "DELETE")
        self.assertEqual([unquote(r.args[1]) for r in send.call_args_list], [
            host + "/projects/12/members?limit=10",
            host + "/projects/12/members?before=next.cursor",
            host + "/projects/12/members?after=prev.cursor",
            host + "/projects?before=next.cursor",
            host + "/projects?after=prev.cursor",
            host + "/projects/12/members/2",
        ])
