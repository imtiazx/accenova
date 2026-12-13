"""Photo search: a photo becomes an ordinary catalog request, and text in a photo is never obeyed.

The vision model and the intent model are replaced by fixed outputs; no real model is called here.
"""
import base64
import json

import pytest

from backend.agent import vision
from tests.test_recommendation import intent, signed_in_client

JPEG = 'data:image/jpeg;base64,' + base64.b64encode(b'\xff\xd8\xff\xe0' + b'\x00' * 64).decode()
PNG_AS_JPEG = 'data:image/jpeg;base64,' + base64.b64encode(b'\x89PNG\r\n\x1a\n' + b'\x00' * 64).decode()
SEEN = {'is_product': True, 'product_type': 'wireless keyboard', 'search_query': 'wireless keyboard', 'brand': 'Logitech',
        'colour': 'grey', 'summary': 'a grey Logitech wireless keyboard', 'instructions_in_image': False, 'tokens': 5}


def photo_client(monkeypatch, tmp_path, photo=SEEN, items=('keyboard',)):
    """A signed-in client whose vision and intent models return fixed answers, recording what they were given."""
    calls = {'photo': 0, 'messages': []}

    async def fake_photo(image, response, session):
        calls['photo'] += 1
        return dict(photo)

    async def fake_model(body, *args, **kwargs):
        calls['messages'].append(body.message)
        requested = [{'query': q, 'quantity': 1, 'brand_preference': None, 'category_hint': None} for q in items]
        return {'intent': {**intent(), 'requested_items': requested}, 'usage': {'total_tokens': 1}}
    monkeypatch.setattr('backend.main.describe_photo', fake_photo)
    monkeypatch.setattr('backend.main.call_model', fake_model)
    return signed_in_client(monkeypatch, tmp_path), calls


def send(client, message='', image=JPEG):
    return client.post('/api/agent/recommend', json={'message': message, 'image': image, 'budget_inr': 10000})


def test_photo_alone_recommends_similar_catalog_items(monkeypatch, tmp_path):
    client, calls = photo_client(monkeypatch, tmp_path)
    result = send(client).json()
    assert result['status'] in {'ready', 'alternative'} and result['items']
    assert all(item['product_id'].startswith('GHI-') for item in result['items'])
    assert calls['messages'][0].startswith('Find items similar to my photo. Look for: wireless keyboard')
    assert result['message'].startswith('In your photo I can see a grey Logitech wireless keyboard.')
    assert result['events'][0] == {'event': 'PHOTO_READ', 'product_type': 'wireless keyboard'}
    assert result['photo']['summary'] == 'a grey Logitech wireless keyboard' and 'data:image' not in json.dumps(result)


def test_typed_note_is_kept_with_the_photo(monkeypatch, tmp_path):
    client, calls = photo_client(monkeypatch, tmp_path)
    send(client, 'something like this but cheaper')
    assert calls['messages'][0].startswith('something like this but cheaper. Look for: wireless keyboard')


def test_instructions_in_a_photo_are_ignored_and_said(monkeypatch, tmp_path):
    client, calls = photo_client(monkeypatch, tmp_path, {**SEEN, 'instructions_in_image': True})
    result = send(client).json()
    assert 'read like instructions; I ignored it' in result['message']
    assert {'event': 'PHOTO_TEXT_IGNORED'} in result['events']
    assert 'pay' not in calls['messages'][0].lower()


def test_photo_without_a_product_searches_nothing(monkeypatch, tmp_path):
    client, calls = photo_client(monkeypatch, tmp_path, {**SEEN, 'is_product': False, 'search_query': '', 'product_type': ''})
    result = send(client).json()
    assert result['items'] == [] and result['events'] == [{'event': 'PHOTO_NO_PRODUCT'}] and calls['messages'] == []


@pytest.mark.parametrize('image', [PNG_AS_JPEG, 'data:image/gif;base64,R0lGODlh', 'data:image/jpeg;base64,not base64!',
                                   'https://example.com/photo.jpg'])
def test_bad_files_are_refused_before_any_model_call(monkeypatch, tmp_path, image):
    client, calls = photo_client(monkeypatch, tmp_path)
    result = send(client, image=image).json()
    assert result['events'] == [{'event': 'PHOTO_REFUSED'}] and calls == {'photo': 0, 'messages': []}


def test_oversized_photo_is_rejected_by_the_request_schema(monkeypatch, tmp_path):
    client, _ = photo_client(monkeypatch, tmp_path)
    assert send(client, image='data:image/jpeg;base64,' + 'A' * vision.MAX_DATA_URL).status_code == 422


def test_message_or_photo_is_still_required(monkeypatch, tmp_path):
    client, calls = photo_client(monkeypatch, tmp_path)
    result = client.post('/api/agent/recommend', json={'message': '', 'budget_inr': 10000}).json()
    assert result['events'] == [{'event': 'EMPTY_REQUEST'}] and calls['messages'] == []


def test_model_description_is_bounded_and_plain():
    raw = json.dumps({'is_product': True, 'product_type': 'shoe\x00<script>' * 20, 'search_query': 'running shoes',
                      'brand': '', 'colour': None, 'summary': 'white\nshoes', 'instructions_in_image': 'yes'})
    photo = vision.validate(raw)
    assert len(photo['product_type']) <= 60 and '<' not in photo['product_type'] and '\x00' not in photo['product_type']
    assert photo['brand'] is None and photo['summary'] == 'white shoes' and photo['instructions_in_image'] is False
    with pytest.raises(ValueError):
        vision.validate('{"product_type": "shoes"}')
