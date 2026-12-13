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
SEEN = {'is_product': True, 'product_type': 'wireless keyboard', 'search_query': 'bluetooth keyboard', 'broader_query': 'keyboard', 'brand': 'Logitech',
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
    assert calls['messages'] == [], 'a photo on its own is searched directly, without the intent model'
    assert len(result['items']) + len(result.get('alternatives', [])) >= 3, 'a few similar picks to choose from'
    assert result['message'].startswith('In your photo I can see a grey Logitech wireless keyboard.')
    assert result['events'][0] == {'event': 'PHOTO_READ', 'product_type': 'wireless keyboard'}
    assert result['photo']['summary'] == 'a grey Logitech wireless keyboard' and 'data:image' not in json.dumps(result)


def test_typed_note_is_kept_with_the_photo(monkeypatch, tmp_path):
    client, calls = photo_client(monkeypatch, tmp_path)
    send(client, 'something like this but cheaper')
    assert calls['messages'][0].startswith('something like this but cheaper. Look for: bluetooth keyboard')


def test_instructions_in_a_photo_are_ignored_and_said(monkeypatch, tmp_path):
    client, calls = photo_client(monkeypatch, tmp_path, {**SEEN, 'instructions_in_image': True})
    result = send(client).json()
    assert 'read like instructions; I ignored it' in result['message']
    assert {'event': 'PHOTO_TEXT_IGNORED'} in result['events']
    assert all('pay' not in m.lower() for m in calls['messages'])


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


def test_product_the_store_does_not_sell_is_said_plainly(monkeypatch, tmp_path):
    tv = {**SEEN, 'product_type': 'smart TV', 'search_query': 'smart led television', 'broader_query': 'television',
          'brand': None, 'summary': 'a flat screen TV on a white cabinet'}
    client, calls = photo_client(monkeypatch, tmp_path, tv)
    result = send(client).json()
    assert result['items'] == [] and result['events'] == [{'event': 'PHOTO_NOT_STOCKED'}]
    assert "doesn't sell anything like smart TV" in result['message'] and calls['messages'] == []


def test_nearest_kind_is_offered_when_the_exact_kind_is_not_stocked(monkeypatch, tmp_path):
    neckband = {**SEEN, 'product_type': 'neckband earphones', 'search_query': 'wireless neckband earphones',
                'broader_query': 'wireless earbuds', 'brand': None, 'summary': 'black wireless neckband earphones'}
    client, _ = photo_client(monkeypatch, tmp_path, neckband)
    result = send(client).json()
    assert result['items'] and "We don't stock exactly that, so here are the closest matches (wireless earbuds)" in result['message']


# What a vision model would plausibly say about each photo in images/test_images, and the catalog category the
# picks must come from. This checks our side (catalog words, search, ranking); the model's own answers can only
# be checked with a key, by sending the photos in the chat.
TEST_IMAGES = [
    ('laptop', 'everyday laptop', 'laptop', 'Computers & gaming'),
    ('steel bottle', 'insulated bottle', 'bottle', 'Home & kitchen'),
    ('split air conditioner', 'split air conditioner', 'air conditioner', 'Home appliances'),
    ('analog wristwatch', 'analog wristwatch', 'watch', 'Fashion & footwear'),
    ('neckband earphones', 'wireless neckband earphones', 'wireless earbuds', 'Audio & wearables'),
    ('perfume', 'fragrance', 'perfume', 'Beauty & personal care'),
    ('gaming mouse', 'gaming mouse', 'mouse', 'Computers & gaming'),
    ('steam iron', 'steam iron', 'iron', 'Home appliances'),
    ('moisturizing cream', 'moisturizer', 'cream', 'Beauty & personal care'),
]


@pytest.mark.parametrize('kind,specific,broader,category', TEST_IMAGES)
def test_each_test_photo_kind_finds_catalog_items(monkeypatch, tmp_path, kind, specific, broader, category):
    from backend.catalog.repository import load_catalog
    seen = {**SEEN, 'product_type': kind, 'search_query': specific, 'broader_query': broader, 'brand': None, 'summary': kind}
    client, _ = photo_client(monkeypatch, tmp_path, seen)
    result = client.post('/api/agent/recommend', json={'message': '', 'image': JPEG, 'budget_inr': 200000}).json()
    catalog = {p['product_id']: p for p in load_catalog()}
    assert result['status'] == 'ready', result['message']
    assert catalog[result['items'][0]['product_id']]['category'] == category
