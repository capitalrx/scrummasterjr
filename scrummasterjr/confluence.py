import os

import requests

from scrummasterjr.error import ScrumMasterJrError


class ConfluenceClient:
    """A small client for the Confluence Cloud v2 API.

    The v1 endpoints that atlassian-python-api calls have been removed from Confluence Cloud (HTTP 410).
    """

    def __init__(self, host=None, user=None, token=None):
        self.__root = f"https://{host or os.environ['JIRA_HOST']}"
        self.__auth = (user or os.environ['JIRA_USER'], token or os.environ['JIRA_TOKEN'])

    def __request(self, verb, path, params=None, data=None):
        response = requests.request(
            verb,
            f"{self.__root}{path}",
            headers={'Accept': 'application/json'},
            auth=self.__auth,
            params=params,
            json=data,
            timeout=60,
        )
        if not response.ok:
            raise ScrumMasterJrError(f"Confluence returned {response.status_code} for {verb} {path}: {response.text}")

        return response.json()

    def getChildPages(self, page_id):
        """Returns the pages directly under a page, in the order they appear in the page tree"""
        pages = []
        path = f"/wiki/api/v2/pages/{page_id}/direct-children"
        params = {'limit': 250, 'sort': 'child-position'}

        while path:
            results = self.__request('GET', path, params=params)
            pages.extend(child for child in results['results'] if child.get('type', 'page') == 'page')
            # The next link already includes the query string
            path = results.get('_links', {}).get('next')
            params = None

        return pages

    def getPage(self, page_id):
        return self.__request('GET', f"/wiki/api/v2/pages/{page_id}", params={'body-format': 'storage'})

    def createPage(self, space_id, parent_id, title, body):
        return self.__request('POST', '/wiki/api/v2/pages', data={
            'spaceId': space_id,
            'parentId': parent_id,
            'status': 'current',
            'title': title,
            'body': {'representation': 'storage', 'value': body},
        })

    def updatePage(self, page, title, body):
        """Updates a page previously returned by getPage

        Confluence rejects the update (409) if someone edited the page after we read it, so their edits aren't lost.
        """
        return self.__request('PUT', f"/wiki/api/v2/pages/{page['id']}", data={
            'id': page['id'],
            'status': 'current',
            'title': title,
            'body': {'representation': 'storage', 'value': body},
            'version': {'number': page['version']['number'] + 1},
        })

    def getPageUrl(self, page):
        return f"{self.__root}/wiki{page['_links']['webui']}"
