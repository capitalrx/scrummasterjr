import os, logging, sys
from datetime import date

from scrummasterjr.confluence import ConfluenceClient
from scrummasterjr.eosreport import EosReport


def generateReport(confluence, template_page_id, parent_page_id, today):
    """Creates the page for the current sprint, unless it already exists

    Returns:
        string - the URL of the new page, or None if there was nothing to do
    """
    reports = [EosReport.fromTitle(child['title'], today) for child in confluence.getChildPages(parent_page_id)]
    reports = [report for report in reports if report]
    if not reports:
        sys.exit(f"Page {parent_page_id} has no End of Sprint reports to continue from")

    previous = reports[-1]
    if previous.end > today:
        print(f"The report for sprint {previous.label} already exists and the sprint hasn't ended, nothing to do")
        return None

    current = previous.next()

    template = confluence.getPage(template_page_id)
    body = template['body']['storage']['value']
    body = body.replace('[sprint {sprint number}]', f'[sprint {current.label}]')
    body = body.replace('[next-sprint {sprint number}]', f'[next-sprint {current.next().label}]')
    body = body.replace('[previous-sprint {sprint number}]', f'[previous-sprint {previous.label}]')

    page = confluence.createPage(template['spaceId'], parent_page_id, current.title, body)
    return confluence.getPageUrl(page)


if __name__ == '__main__':

    logging.basicConfig(
        level=os.getenv('LOG_LEVEL', 'INFO')
    )

    url = generateReport(ConfluenceClient(), os.environ["TEMPLATE_PAGE_ID"], os.environ["PARENT_PAGE_ID"], date.today())
    if url:
        # The workflow reads the URL from the last line
        print(url)
