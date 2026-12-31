import os, logging
from datetime import date

from scrummasterjr.confluence import ConfluenceClient
from scrummasterjr.eosreport import EosReport, PENDING_PREFIX
from scrummasterjr.jira import Jira


def updateReport(jira, confluence, parent_page_id, today):
    """Fills in the oldest pending report whose sprint has ended

    Returns:
        tuple - the sprint label (like 26.25) and page URL, or None if there was nothing to do
    """
    for child in confluence.getChildPages(parent_page_id):
        report = EosReport.fromTitle(child['title'], today)
        if not report or not report.pending:
            continue

        if report.end > today:
            print(f"Sprint {report.label} hasn't ended yet, skipping its report")
            continue

        url = confluence.getPageUrl(confluence.getPage(child['id']))
        print(f"Updating page {url}")
        page = jira.updateNotionSummaryPage(url, child['title'].replace(PENDING_PREFIX, ''))
        return report.label, confluence.getPageUrl(page)

    print("No reports are ready for metrics, nothing to do")
    return None


if __name__ == '__main__':

    logging.basicConfig(
        level=os.getenv('LOG_LEVEL', 'INFO')
    )

    jira = Jira(os.environ["JIRA_HOST"], os.environ["JIRA_USER"], os.environ["JIRA_TOKEN"])

    result = updateReport(jira, ConfluenceClient(), os.environ["PARENT_PAGE_ID"], date.today())
    if result:
        label, url = result
        if 'GITHUB_OUTPUT' in os.environ:
            with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
                output.write(f"sprint={label}\n")
        # The workflow reads the URL from the last line
        print(url)
