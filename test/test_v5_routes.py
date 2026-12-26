"""Check generated v5 requests without contacting a server."""
import json
import unittest
from io import BytesIO
from unittest.mock import patch

from urllib3 import HTTPResponse

from postmypost_rest_sdk import v5


class ModuleRoutesTest(unittest.TestCase):
    def test_initialize_board(self):
        host = "http://127.0.0.1:18090/v5"
        config = v5.Configuration(host=host, access_token="local-test")
        with v5.ApiClient(config) as client, patch.object(client.rest_client.pool_manager, "request") as send:
            send.return_value = HTTPResponse(status=201, body=BytesIO())
            board = v5.CreateTaskBoardRequest(project_id=12, initialize=True)
            v5.TasksApi(client).create_task_board_without_preload_content(board)
            self.assertEqual(send.call_args.args, ("POST", host + "/tasks/boards"))
            body = json.loads(send.call_args.kwargs["body"])
            self.assertEqual(body["project_id"], 12)
            self.assertIs(body["initialize"], True)
        with self.assertRaises(ValueError):
            v5.CreateTaskBoardRequest(project_id=12, initialize=False)

    def test_module_routes(self):
        host = "http://127.0.0.1:18090/v5"
        config = v5.Configuration(host=host, access_token="local-test")
        with v5.ApiClient(config) as client, patch.object(client.rest_client.pool_manager, "request") as send:
            project = {"project_id": 12}
            board = {**project, "board_id": 7}
            pixta = v5.PixtaApi(client)
            location = v5.LocationApi(client)
            discussion = v5.DiscussionApi(client)
            publications = v5.PublicationsApi(client)
            tasks = v5.TasksApi(client)
            modules = v5.ModulesApi(client)
            widgets = v5.WidgetsApi(client)
            routes = [
                (v5.AccountsApi(client).get_accounts_without_preload_content, project,
                 "/accounts?project_id=12"),
                (pixta.get_pixta_documents_without_preload_content, project, "/pixta/documents?project_id=12"),
                (pixta.get_pixta_tools_without_preload_content, {}, "/pixta/tools"),
                (pixta.get_pixta_export_without_preload_content, {"id": 42}, "/pixta/exports/42"),
                (location.get_locations_without_preload_content, project, "/location/places?project_id=12"),
                (location.get_location_suggestions_without_preload_content, {**project, "q": "Park"},
                 "/location/suggestions?project_id=12&q=Park"),
                (location.get_location_rules_without_preload_content, project, "/location/rules?project_id=12"),
                (discussion.get_discussion_comments_without_preload_content, {**project, "publication_id": 42},
                 "/discussion/comments?project_id=12&publication_id=42"),
                (publications.get_publication_preview_without_preload_content, {"id": 42},
                 "/publications/42/preview"),
                (publications.get_publication_history_without_preload_content, {"id": 42},
                 "/publications/42/history"),
                (publications.get_publication_history_without_preload_content, {"id": 42, "before": "next.cursor"},
                 "/publications/42/history?before=next.cursor"),
                (publications.get_publication_history_without_preload_content, {"id": 42, "after": "prev.cursor"},
                 "/publications/42/history?after=prev.cursor"),
                (v5.PlanningApi(client).get_publication_calendar_without_preload_content, project,
                 "/planning/calendar?project_id=12"),
                (v5.PublishingApi(client).get_tag_rules_without_preload_content, project,
                 "/publishing/rules/hashtags?project_id=12"),
                (v5.AutomationApi(client).get_automation_runs_without_preload_content, {**project, "workflow_id": 8},
                 "/automation/runs?project_id=12&workflow_id=8"),
                (v5.MediaApi(client).get_file_without_preload_content, {"id": 10}, "/media/files/10"),
                (modules.get_modules_without_preload_content, {}, "/modules/catalog"),
                (modules.get_project_modules_without_preload_content, project,
                 "/modules/connections?project_id=12"),
                (widgets.get_widgets_without_preload_content, {}, "/widgets/catalog"),
                (widgets.get_project_widgets_without_preload_content, project,
                 "/widgets/placements?project_id=12"),
                (v5.NotificationsApi(client).get_notification_rules_without_preload_content, project,
                 "/notifications/recipients?project_id=12"),
                (v5.SettingsApi(client).get_quick_answers_without_preload_content, project,
                 "/settings/quick-answers?project_id=12"),
                (v5.SocialApi(client).get_social_posts_without_preload_content, {"account_id": 1},
                 "/social/posts?account_id=1"),
                (tasks.get_task_steps_without_preload_content, board, "/tasks/columns?project_id=12&board_id=7"),
                (tasks.get_tasks_without_preload_content, board, "/tasks/cards?project_id=12&board_id=7"),
            ]
            for method, params, path in routes:
                with self.subTest(path=path):
                    send.return_value = HTTPResponse(status=200, body=BytesIO())
                    method(**params)
                    self.assertEqual(send.call_args.args, ("GET", host + path))

            send.return_value = HTTPResponse(status=204, body=BytesIO())
            discussion.mark_discussion_read(id=5)
            self.assertEqual(send.call_args.args, ("PUT", host + "/discussion/comments/5/read"))
