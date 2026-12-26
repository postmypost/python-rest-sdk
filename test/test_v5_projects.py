import json
import unittest
from io import BytesIO
from unittest.mock import patch
from urllib.parse import unquote

from urllib3 import HTTPResponse

from postmypost_rest_sdk import ProjectsApi, v5


class ProjectsPreviewTest(unittest.TestCase):
    def test_partial_update_preserves_omitted_avatar(self):
        self.assertEqual(v5.UpdateProjectRequest.from_dict({"color": 0}).to_dict(), {"color": 0})
        self.assertEqual(v5.UpdateProjectRequest.from_json('{"avatar_file_id":null}').to_dict(),
                         {"avatar_file_id": None})

    def test_nested_patch_keeps_only_explicit_fields(self):
        for settings in ({"publication_time": "12:30:00"},
                         {"hashtag_min": 0, "hashtag_max": 3},
                         {"hashtag_min": None},
                         {"hashtag_min": None, "hashtag_max": None}):
            body = {"settings": settings}
            self.assertEqual(v5.UpdateProjectRequest.from_json(json.dumps(body)).to_dict(), body)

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
        detail = {**project, "settings": settings}
        order = "a" * 64
        patch_body = {"settings": {"hashtag_min": None, "hashtag_max": None},
                      "previous_index": 1, "current_index": 0, "order_version": order}
        pagination = {"next": "next.cursor", "previous": None}

        with v5.ApiClient(config) as client, patch.object(client.rest_client.pool_manager, "request") as send:
            api = v5.ProjectsApi(client)
            send.side_effect = [
                HTTPResponse(status=201, headers={"Etag": '"v1"'}, body=json.dumps(detail).encode()),
                HTTPResponse(status=200, headers={"X-Order-Version": order},
                             body=json.dumps({"data": [project], "pagination": pagination}).encode()),
                HTTPResponse(status=200, body=json.dumps(detail).encode()),
                HTTPResponse(status=200, body=json.dumps(detail).encode()),
                HTTPResponse(status=200, body=json.dumps(detail).encode()),
            ]
            created = api.create_project_with_http_info(
                create_project_request=v5.CreateProjectRequest(**body), idempotency_key="create-1", accept_language="ru",
            )
            result = api.get_projects_with_http_info(sort="name:asc,id:desc", limit=10)
            api.update_project(id=1, update_project_request=v5.UpdateProjectRequest(color=0),
                               if_match=created.headers["Etag"])
            api.update_project(id=1, update_project_request=v5.UpdateProjectRequest(avatar_file_id=None))
            saved = api.update_project(id=1, update_project_request=v5.UpdateProjectRequest.from_dict(patch_body))

        create, listing, edit, clear, save = send.call_args_list
        self.assertEqual(create.args, ("POST", host + "/projects"))
        self.assertEqual(create.kwargs["headers"]["Idempotency-Key"], "create-1")
        self.assertEqual(create.kwargs["headers"]["Accept-Language"], "ru")
        self.assertEqual(edit.kwargs["headers"]["If-Match"], '"v1"')
        self.assertEqual(result.headers["X-Order-Version"], order)
        self.assertEqual(json.loads(create.kwargs["body"]), body)
        self.assertEqual(unquote(listing.args[1]), host + "/projects?sort=name:asc,id:desc&limit=10")
        self.assertEqual(edit.args, ("PATCH", host + "/projects/1"))
        self.assertEqual(json.loads(edit.kwargs["body"]), {"color": 0})
        self.assertEqual(json.loads(clear.kwargs["body"]), {"avatar_file_id": None})
        self.assertEqual(save.args, ("PATCH", host + "/projects/1"))
        self.assertEqual(json.loads(save.kwargs["body"]), patch_body)
        self.assertEqual(saved.settings.to_dict(), settings)
        self.assertNotIn("settings", result.data.data[0].to_dict())
        for request in send.call_args_list:
            self.assertEqual(request.kwargs["headers"]["Authorization"], "Bearer local-test")
        self.assertEqual(created.data.to_dict(), detail)
        self.assertIsInstance(result.data.data[0], v5.ProjectSummary)
        self.assertEqual(result.data.data[0].to_dict(), project)
        self.assertEqual(result.data.pagination.to_dict(), pagination)

    def test_project_members_and_standalone_cursors(self):
        host = "http://127.0.0.1:18090/v5"
        config = v5.Configuration(host=host, access_token="local-test")
        member = {"project_id": 12, "id": 1, "user_id": 2, "name": "User 2", "version": "a" * 64,
                  "access_type": 2, "user_type": 1, "rule_names": ["postProjectPublicationIndex"]}
        pagination = {"next": "next.cursor", "previous": "prev.cursor"}
        with v5.ApiClient(config) as client, patch.object(client.rest_client.pool_manager, "request") as send:
            api = v5.ProjectsApi(client)
            send.side_effect = [
                HTTPResponse(status=200, body=json.dumps({"data": data, "pagination": pagination}).encode())
                for data in ([member], [], [], [], [])
            ] + [HTTPResponse(status=204, body=BytesIO())]
            page = api.get_project_members(id=12, limit=10)
            row = page.data[0]
            self.assertEqual(row.project_id, 12)
            api.get_project_members(id=12, before=page.pagination.next)
            api.get_project_members(id=12, after=page.pagination.previous)
            api.get_projects(before="next.cursor")
            api.get_projects(after="prev.cursor")
            api.remove_project_member(id=12, member_id=row.id, if_match=f'"{row.version}"')
        self.assertEqual(send.call_args.args[0], "DELETE")
        self.assertEqual(send.call_args.kwargs["headers"]["If-Match"], f'"{member["version"]}"')
        self.assertEqual([unquote(r.args[1]) for r in send.call_args_list], [
            host + "/projects/12/members?limit=10",
            host + "/projects/12/members?before=next.cursor",
            host + "/projects/12/members?after=prev.cursor",
            host + "/projects?before=next.cursor",
            host + "/projects?after=prev.cursor",
            host + "/projects/12/members/1",
        ])

    def test_invitations(self):
        host = "http://127.0.0.1:18090/v5"
        url = host + "/projects/12/invitations"
        config = v5.Configuration(host=host, access_token="local-test")
        body = {"email": "colleague@example.test", "rule_names": ["postProjectPublicationIndex"]}
        pending = {**body, "id": 23, "project_id": 12, "status": "pending", "user_type": 1, "user_id": None}
        page = {"data": [pending], "pagination": {"next": None, "previous": None}}
        with v5.ApiClient(config) as client, patch.object(client.rest_client.pool_manager, "request") as send:
            api = v5.ProjectsApi(client)
            send.side_effect = [
                HTTPResponse(status=201, body=json.dumps(pending).encode()),
                HTTPResponse(status=200, body=json.dumps(page).encode()),
                HTTPResponse(status=204, body=BytesIO()),
            ]
            invite = api.create_project_invitation(12, v5.CreateProjectInvitationRequest(**body))
            self.assertEqual(invite.to_dict(), pending)
            self.assertEqual(api.get_project_invitations(12, before="next.cursor").data, [invite])
            api.cancel_project_invitation(12, invite.id)
        create, listing, cancel = send.call_args_list
        self.assertEqual(create.args, ("POST", url))
        self.assertEqual(json.loads(create.kwargs["body"]), body)
        self.assertEqual(listing.args, ("GET", url + "?before=next.cursor"))
        self.assertEqual(cancel.args, ("DELETE", url + "/23"))

    def test_invite_with_selected_access_rule(self):
        host = "http://127.0.0.1:18090/v5"
        config = v5.Configuration(host=host, access_token="local-test")
        choices = {"data": [
            {"name": "postProjectPublicationModeration", "group": "general", "title": "Управление публикациями"},
            {"name": "postProjectPublicationIndex", "group": "general", "title": "Просмотр публикаций",
             "parent_name": "postProjectPublicationModeration"},
        ]}
        body = {"email": "colleague@example.test", "rule_names": ["postProjectPublicationIndex"]}
        pending = {**body, "id": 23, "project_id": 12, "status": "pending", "user_type": 1, "user_id": None}
        with v5.ApiClient(config) as client, patch.object(client.rest_client.pool_manager, "request") as send:
            api = v5.ProjectsApi(client)
            send.side_effect = [
                HTTPResponse(status=200, body=json.dumps(choices).encode()),
                HTTPResponse(status=200, body=json.dumps(choices).encode()),
                HTTPResponse(status=201, body=json.dumps(pending).encode()),
            ]
            api.get_project_access_rules(project_id=12)
            rules = api.get_project_access_rules(project_id=12, accept_language="ru").data
            selected = next(rule for rule in rules if rule.name == v5.ProjectRuleName.POSTPROJECTPUBLICATIONINDEX)
            self.assertEqual(selected.title, "Просмотр публикаций")
            self.assertIs(selected.parent_name, v5.ProjectRuleName.POSTPROJECTPUBLICATIONMODERATION)
            api.create_project_invitation(12, v5.CreateProjectInvitationRequest(
                email=body["email"], rule_names=[selected.name],
            ))
        default, localized, invite = send.call_args_list
        self.assertEqual(localized.args, ("GET", host + "/access-rules?project_id=12"))
        self.assertNotIn("Accept-Language", default.kwargs["headers"])
        self.assertEqual(localized.kwargs["headers"]["Accept-Language"], "ru")
        self.assertEqual(json.loads(invite.kwargs["body"]), body)

    def test_timezones_and_field_errors(self):
        host = "http://127.0.0.1:18090/v5"
        config = v5.Configuration(host=host, access_token="local-test")
        page = {"data": [{"id": 1, "name": "Asia/Kathmandu", "utc_offset": 5.75}],
                "pagination": {"next": "next.cursor", "previous": None}}
        error = {"name": "UnprocessableEntityError", "code": "validation_failed", "status": 422,
                 "message": "Validation failed.", "errors": [
                     {"field": "settings.hashtag_max", "code": "max", "message": "Too large.", "params": {"max": 30}},
                 ]}
        with v5.ApiClient(config) as client, patch.object(client.rest_client.pool_manager, "request") as send:
            send.side_effect = [
                HTTPResponse(status=200, headers={"X-Request-Id": "req-1"}, body=json.dumps(page).encode()),
                HTTPResponse(status=200, body=json.dumps(page).encode()),
                HTTPResponse(status=422, body=json.dumps(error).encode()),
            ]
            zones = v5.ReferenceApi(client)
            first = zones.get_timezones_with_http_info(name="Asia", limit=1)
            self.assertEqual(first.headers["X-Request-Id"], "req-1")
            self.assertEqual(first.data.data[0].utc_offset, 5.75)
            zones.get_timezones(before=first.data.pagination.next)
            self.assertEqual(send.call_args.args, ("GET", host + "/reference/timezones?before=next.cursor"))
            with self.assertRaises(v5.ApiException) as raised:
                v5.ProjectsApi(client).update_project(id=1, update_project_request=v5.UpdateProjectRequest(color=1))
            self.assertEqual(raised.exception.data.to_dict(), error)
