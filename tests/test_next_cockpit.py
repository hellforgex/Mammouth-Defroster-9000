import asyncio
import copy
from contextlib import closing
from datetime import datetime

import pytest
from modules import tasks_kanban as kanban


def test_kanban_preview_cutoff_and_recheck(monkeypatch, tmp_path):
    monkeypatch.setattr(kanban, 'DB_PATH', tmp_path / 'tasks.db')
    now = datetime(2026, 12, 4, 12)
    with closing(kanban._get_db()) as db, db:
        db.executemany('INSERT INTO tasks(title,status,created_at,updated_at) VALUES (?,?,?,?)', [
            (title, state, stamp, stamp) for title, state, stamp in [
                ('old', 'done', '2026-11-01'), ('reopened', 'done', '2026-11-01'),
                ('edited', 'done', '2026-11-01'), ('active', 'in_progress', '2026-11-01'),
                ('blocked', 'blocked', '2026-11-01'), ('boundary', 'done', '2026-11-04T12:00:00'),
                ('malformed', 'done', 'unknown'), ('new', 'done', '2026-12-01'),
            ]])
    preview = kanban.preview_completed_cleanup(30, now=now)
    assert [r['title'] for r in preview] == ['old', 'reopened', 'edited']
    assert len(kanban.task_list()) == 8
    kanban.task_update(preview[1]['id'], status='todo')
    kanban.task_update(preview[2]['id'], title='edited after preview')
    assert kanban.delete_previewed_completed(30, preview, now=now) == 1
    assert {r['title'] for r in kanban.task_list()} == {
        'reopened', 'edited after preview', 'active', 'blocked', 'boundary', 'malformed', 'new',
    }


@pytest.mark.parametrize('days', [0, -1, True, 2.5, '30', 36501])
def test_invalid_retention(days):
    with pytest.raises(ValueError):
        kanban.preview_completed_cleanup(days)


def test_handoff_draft_keeps_description_opt_in():
    card = {'id': 42, 'status': 'blocked', 'title': 'Übergabe prüfen', 'description': 'context notes'}
    text = kanban.format_handoff(card)
    assert '#42' in text and 'Übergabe prüfen' in text and 'blocked' in text
    assert 'context notes' not in text
    assert 'context notes' in kanban.format_handoff(card, include_description=True)


def test_mcp_selection_lists_and_denies_direct_dispatch_and_schema(monkeypatch):
    import config
    import server
    from fastmcp import Client

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg['server'].update(tool_profile='all', tool_listing='full', tool_allowlist=['defroster_catalog', 'defroster_execute_tool'])
    monkeypatch.setattr(server, 'load_config', lambda: cfg)

    async def check():
        async with Client(server.mcp) as client:
            assert {t.name for t in await client.list_tools()} == {'defroster_catalog', 'defroster_execute_tool'}
            denied = await client.call_tool('defroster_health_check', {}, raise_on_error=False)
            assert denied.is_error
            result = await server.defroster_execute_tool('defroster_health_check', {})
            assert result['status'] == 'error'
            restricted = await client.call_tool('defroster_catalog', {'tool_schema': 'defroster_health_check'})
            assert 'not_found' in restricted.content[0].text
            cfg['server']['tool_allowlist'] = []
            assert await client.list_tools() == []
            cfg['server']['tool_allowlist'] = 'defroster_health_check'
            assert await client.list_tools() == []
            cfg['server']['tool_allowlist'] = None
            assert 'defroster_health_check' in {t.name for t in await client.list_tools()}

    asyncio.run(check())


def test_selection_cannot_expand_profile_or_disabled_module():
    import server

    cfg = {'server': {'tool_profile': 'mammouth_safe', 'tool_allowlist': ['tab_send', 'file_read']},
           'modules': {'tab_control': {'enabled': True}, 'file_ops': {'enabled': False}}}
    assert not server._selection_allows_tool('tab_send', cfg)
    assert not server._selection_allows_tool('file_read', cfg)
