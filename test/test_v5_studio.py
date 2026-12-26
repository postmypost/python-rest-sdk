import json
import unittest
from io import BytesIO
from unittest.mock import patch

from pydantic import ValidationError
from urllib3 import HTTPResponse

from postmypost_rest_sdk import v5


class StudioPublicationTest(unittest.TestCase):
    def test_variant_and_partial_update(self):
        create = {"project_id": 1, "post_at": "2030-01-18T12:30:15+03:00", "variants": [{
            "account_ids": [12], "format": "short_video", "media": [{"file_id": 23, "cover_file_id": None}],
            "instagram": {"share_to_feed": False}, "ai_generated": False,
        }]}
        move = {"publication_id": 33, "post_at": "2030-01-19T12:30:15+03:00"}
        change = {"publication_id": 33, "internal_name": None}
        base = "http://127.0.0.1:18090/v5"
        with v5.ApiClient(v5.Configuration(host=base)) as client, patch.object(
            client.rest_client.pool_manager, "request"
        ) as send:
            send.side_effect = [HTTPResponse(status=status, body=b"{}") for status in (201, 200, 200)]
            api = v5.StudioContentApi(client)
            api.studio_content_create_without_preload_content(v5.StudioPublicationCreate.from_dict(create))
            api.studio_content_update_without_preload_content(v5.StudioPublicationPatch.from_dict(move))
            api.studio_content_update_without_preload_content(v5.StudioPublicationPatch.from_dict(change))
        expected = [("create", create), ("update", move), ("update", change)]
        self.assertEqual(len(send.call_args_list), len(expected))
        for call, (name, body) in zip(send.call_args_list, expected):
            self.assertEqual(call.args[:2], ("POST", base + "/studio.content." + name))
            self.assertEqual(json.loads(call.kwargs["body"]), body)

    def test_post_at_is_required_on_create_and_cannot_be_cleared(self):
        draft = {"project_id": 1, "variants": [{"account_ids": [12], "text": "Hello"}]}
        for fields in (draft, {**draft, "post_at": None}):
            with self.assertRaisesRegex(ValidationError, "post_at"):
                v5.StudioPublicationCreate.from_dict(fields)
        with self.assertRaisesRegex(ValidationError, "post_at"):
            v5.StudioPublicationPatch.from_dict({"publication_id": 33, "post_at": None, "internal_name": "Hello"})

    def test_rejects_obsolete_date_even_with_other_fields(self):
        date = "2030-01-18T12:30:15+03:00"
        draft = {"project_id": 1, "post_at": date, "variants": [{"account_ids": [12], "text": "Hello"}]}
        for model, fields in ((v5.StudioPublicationCreate, draft), (v5.StudioPublicationPatch, {"publication_id": 33})):
            with self.subTest(model=model.__name__), self.assertRaisesRegex(ValidationError, "planned_for"):
                model.from_dict({**fields, "internal_name": "Hello", "planned_for": date})

    def test_media_create(self):
        body = {"project_id": 7, "source_file_id": 41, "cover_file_id": 42}
        created = {"file_id": 43, **body}
        base = "http://127.0.0.1:18090/v5"
        with v5.ApiClient(v5.Configuration(host=base)) as client, patch.object(
            client.rest_client.pool_manager, "request"
        ) as send:
            send.return_value = HTTPResponse(
                status=201, headers={"Content-Type": "application/json"}, body=BytesIO(json.dumps(created).encode())
            )
            result = v5.StudioMediaApi(client).studio_media_create(
                v5.StudioMediaCreate.from_dict(body), idempotency_key="video-cover-41-42"
            )
        send.assert_called_once()
        self.assertEqual(send.call_args.args[:2], ("POST", base + "/studio.media.create"))
        self.assertEqual(json.loads(send.call_args.kwargs["body"]), body)
        self.assertEqual(send.call_args.kwargs["headers"]["Idempotency-Key"], "video-cover-41-42")
        self.assertEqual(result.to_dict(), created)
