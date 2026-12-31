from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from generate_eos_report_page import generateReport
from run_end_of_sprint_metrics import updateReport
from scrummasterjr.confluence import ConfluenceClient
from scrummasterjr.confluencepage import ConfluencePage
from scrummasterjr.eosreport import EosReport
from scrummasterjr.error import ScrumMasterJrError
from scrummasterjr.jira import Jira

SPRINT_24 = 'End of Sprint 24 Report - 11/26 to 12/10'
SPRINT_25 = '[PENDING METRICS] End of Sprint 25 Report - 12/10 to 12/24'
SPRINT_26 = '[PENDING METRICS] End of Sprint 26 Report - 12/24 to 01/07'


def fakeConfluence(*titles):
    confluence = MagicMock()
    confluence.getChildPages.return_value = [{'id': str(i), 'title': title} for i, title in enumerate(titles)]
    confluence.getPage.return_value = {
        'spaceId': '99',
        'body': {'storage': {'value': '<p>[sprint {sprint number}] [next-sprint {sprint number}] [previous-sprint {sprint number}]</p>'}},
    }
    confluence.getPageUrl.return_value = 'https://example.com/page'
    return confluence


@pytest.mark.parametrize('title, today, label, pending', [
    (SPRINT_24, date(2026, 12, 14), '26.24', False),
    (SPRINT_25, date(2027, 1, 4), '26.25', True),
    (SPRINT_26, date(2026, 12, 28), '26.26', True),
    (SPRINT_26, date(2027, 1, 7), '26.26', True),
    ('End of Sprint 1 Report - 1/7 to 1/21', date(2027, 1, 11), '27.01', False),
])
def test_report_from_title(title, today, label, pending):
    report = EosReport.fromTitle(title, today)
    assert (report.label, report.pending) == (label, pending)


def test_report_from_other_title():
    assert EosReport.fromTitle('Guidelines for End of Sprint 25 Report', date(2026, 12, 14)) is None


@pytest.mark.parametrize('titles, today, title, body', [
    # The first Monday of the sprint, even if the last report is still waiting for metrics
    ([SPRINT_24, SPRINT_25], date(2026, 12, 28), SPRINT_26, '<p>[sprint 26.26] [next-sprint 27.01] [previous-sprint 26.25]</p>'),
    # Catching up after the new year
    ([SPRINT_24, SPRINT_25], date(2027, 1, 4), SPRINT_26, '<p>[sprint 26.26] [next-sprint 27.01] [previous-sprint 26.25]</p>'),
    # Numbers restart in the new year
    ([SPRINT_26], date(2027, 1, 11), '[PENDING METRICS] End of Sprint 1 Report - 01/07 to 01/21', '<p>[sprint 27.01] [next-sprint 27.02] [previous-sprint 26.26]</p>'),
    # Other pages are ignored
    ([SPRINT_24, 'Notes'], date(2026, 12, 14), SPRINT_25, '<p>[sprint 26.25] [next-sprint 26.26] [previous-sprint 26.24]</p>'),
])
def test_generate_report(titles, today, title, body):
    confluence = fakeConfluence(*titles)
    assert generateReport(confluence, 'template', 'parent', today) == 'https://example.com/page'
    confluence.createPage.assert_called_once_with('99', 'parent', title, body)


def test_generate_report_only_once_per_sprint():
    confluence = fakeConfluence(SPRINT_24, SPRINT_25)
    assert generateReport(confluence, 'template', 'parent', date(2026, 12, 21)) is None
    confluence.createPage.assert_not_called()


def test_generate_report_needs_a_previous_report():
    with pytest.raises(SystemExit):
        generateReport(fakeConfluence('Notes'), 'template', 'parent', date(2026, 12, 21))


def test_metrics_update_oldest_finished_report():
    jira = MagicMock()
    result = updateReport(jira, fakeConfluence(SPRINT_24, SPRINT_25, SPRINT_26), 'parent', date(2027, 1, 7))
    assert result == ('26.25', 'https://example.com/page')
    jira.updateNotionSummaryPage.assert_called_once_with('https://example.com/page', 'End of Sprint 25 Report - 12/10 to 12/24')


def test_metrics_wait_for_the_sprint_to_end():
    jira = MagicMock()
    assert updateReport(jira, fakeConfluence(SPRINT_24, SPRINT_25), 'parent', date(2026, 12, 17)) is None
    jira.updateNotionSummaryPage.assert_not_called()


def response(body, status=200):
    return MagicMock(ok=status < 400, status_code=status, text=str(body), json=lambda: body)


@patch('scrummasterjr.confluence.requests.request')
def test_child_pages_follow_pagination(request):
    request.side_effect = [
        response({'results': [{'id': '1', 'type': 'page'}, {'id': '2', 'type': 'folder'}], '_links': {'next': '/wiki/api/v2/next?cursor=a'}}),
        response({'results': [{'id': '3', 'type': 'page'}], '_links': {}}),
    ]
    assert [page['id'] for page in ConfluenceClient('host', 'user', 'token').getChildPages('0')] == ['1', '3']
    assert request.call_args_list[1].args == ('GET', 'https://host/wiki/api/v2/next?cursor=a')


@patch('scrummasterjr.confluence.requests.request')
def test_confluence_errors_are_raised(request):
    request.return_value = response('This deprecated endpoint has been removed.', 410)
    with pytest.raises(ScrumMasterJrError, match='410'):
        ConfluenceClient('host', 'user', 'token').getPage('0')


@pytest.mark.parametrize('letters, label, found', [
    ('SG', '26.26', '26.26 SG 12/23-1/6'),
    ('H', '26.26', '26.26H 12/23 - 1/6 [Q4]'),
    (None, '26.26', '26.26 SG 12/23-1/6'),
    ('X', '26.26', None),
])
def test_summary_sprint_matching(letters, label, found):
    jira = Jira('host', 'user', 'token')
    jira.summary = {'board_id': '1', 'specific_sprint_name_match': letters}
    jira.getSprintsInBoard = lambda board_id: [{'name': '26.26 SG 12/23-1/6'}, {'name': '26.26H 12/23 - 1/6 [Q4]'}]
    sprint = jira.getSummarySprint(label)
    assert (sprint and sprint['name']) == found


PAGE = '<div><p>[sprint 26.25]</p>' + ''.join(
    f'<p>[board {board} H 5 1]</p><div><p>[sprint-goal]</p></div><p>[points-committed] points</p><p>[items-added-link]</p>' for board in (1, 2)
) + '</div>'


def updatePage(metrics):
    page = {'id': '5', 'title': SPRINT_25, 'version': {'number': 3}, 'body': {'storage': {'value': PAGE}}}
    with patch('scrummasterjr.confluencepage.ConfluenceClient') as client:
        client.return_value.getPage.return_value = page
        ConfluencePage('https://host/wiki/spaces/PS/pages/5/Title').searchAndReplace(
            {}, [r'\[sprint ', r'\[board '], lambda tag: dict(metrics.get(tag, {})), 'New title')
        return client.return_value.updatePage


def test_missing_boards_show_as_not_available():
    update = updatePage({'[board 2 H 5 1]': {'[points-committed]': '40', '[items-added-link]': '<a href="x">2 Added Issues</a>'}})
    _, title, body = update.call_args.args
    assert title == 'New title'
    assert body.count('N/A points') == 1
    assert '<p>N/A</p>' in body
    assert '40 points' in body
    assert '2 Added Issues' in body
    assert '[' not in body


def test_page_is_not_updated_without_any_metrics():
    with pytest.raises(ScrumMasterJrError):
        updatePage({})
