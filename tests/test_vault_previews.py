import hashlib
import json

import pytest
from lxml import html
from test_vault_summary_ui import rendered_vault  # noqa: F401
from eisledger import vault_ui


def publish(root, content=b'%PDF-1.4\nfixture', content_type='application/pdf'):
    handle = 'doc_' + 'e' * 24
    (root / 'preview-file').write_bytes(content)
    manifest = json.loads((root / 'manifest.json').read_text())
    manifest['downloads'] = {handle: {'source': 'public', 'path': 'preview-file',
        'filename': 'Original file.pdf', 'content_type': content_type,
        'sha256': hashlib.sha256(content).hexdigest()}}
    (root / 'manifest.json').write_text(json.dumps(manifest))
    return handle


@pytest.mark.parametrize('content_type', ['application/pdf', 'image/png', 'image/jpeg', 'image/gif', 'image/webp', 'text/plain'])
def test_preview_is_inline_download_stays_attachment(rendered_vault, content_type):
    client, root, _ = rendered_vault
    handle = publish(root, content_type=content_type)
    preview = client.get('/vault/previews/' + handle)
    download = client.get('/vault/downloads/' + handle)
    assert preview.status_code == download.status_code == 200
    assert preview.content == download.content
    assert preview.headers['content-disposition'].startswith('inline;')
    assert download.headers['content-disposition'].startswith('attachment;')
    assert preview.headers['cache-control'] == 'private, no-store'
    assert preview.headers['content-security-policy'].startswith("default-src 'none'; sandbox;")
    assert preview.headers['x-content-type-options'] == 'nosniff'


@pytest.mark.parametrize('content_type', ['text/html', 'image/svg+xml', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'])
def test_unsupported_preview_never_serves_active_document_content(rendered_vault, content_type):
    client, root, _ = rendered_vault
    handle = publish(root, b'<script>untrusted-content()</script>', content_type)
    response = client.get('/vault/previews/' + handle)
    assert response.status_code == 200
    assert 'Preview unavailable' in response.text
    assert 'untrusted-content' not in response.text
    assert f'href="/vault/downloads/{handle}"' in response.text


def test_preview_reuses_session_manifest_and_integrity_checks(rendered_vault):
    client, root, _ = rendered_vault
    handle = publish(root)
    assert client.get('/vault/previews/doc_' + 'f' * 24).status_code == 404
    (root / 'preview-file').write_bytes(b'changed')
    assert client.get('/vault/previews/' + handle).status_code == 503
    client.cookies.clear()
    assert client.get('/vault/previews/' + handle).status_code == 401


def test_titles_open_links_and_download_actions_are_distinct():
    handle = 'doc_' + 'e' * 24
    doc = {'title': 'Original file', 'filename': 'original.pdf', 'handle': handle}
    for content in [vault_ui.render_documents({'documents': [doc]}), vault_ui._doc_rows([doc]),
                    vault_ui._document_slots([doc]), vault_ui._payroll_doc_links([doc])]:
        tree = html.fromstring(content)
        previews = tree.xpath('//a[starts-with(@href,"/vault/previews/")]')
        downloads = tree.xpath('//a[starts-with(@href,"/vault/downloads/")]')
        assert previews and downloads
        assert all(a.get('target') == '_blank' and a.get('rel') == 'noopener' for a in previews)
        assert all('Download' in (a.get('aria-label') or a.text_content()) for a in downloads)
        assert not any('Open' in a.text_content() for a in downloads)
