import logging
import re
from collections import deque

from bs4 import BeautifulSoup

from scrummasterjr.confluence import ConfluenceClient
from scrummasterjr.error import ScrumMasterJrError

# Shown as N/A when we can't find a team's board or sprint
BOARD_TAGS = [
    '[sprint-goal]',
    '[points-committed]',
    '[points-completed]',
    '[delta-points-committed]',
    '[previous-points-committed]',
    '[items-added-link]',
    '[items-not-completed-link]',
    '[predictability-commitments]',
    '[delta-predictability-commitments]',
    '[previous-predictability-commitments]',
    '[dev-points]',
    '[dev-count]',
    '[points-per-dev]',
    '[design-points-committed]',
    '[design-points-completed]',
    '[bugs-completed]',
    '[points-prod-support]',
    '[average-unplanned-completed-points]',
    '[average-design-points]',
    '[average-velocity]',
    '[next-sprint-goal]',
    '[next-points-committed]',
    '[next-items-committed]',
]

class ConfluencePage:

    def __init__(self, page_url):
        self.__client = ConfluenceClient()
        self.page_id = re.search("(\d*)\/[^\/]*$", page_url).groups()[0]
        logging.info(f"Page URL: {page_url}\nPage ID: {self.page_id}")
        self.page = self.__client.getPage(self.page_id)
        self.contents = self.page['body']['storage']['value']
        self.queue = None

    def searchAndReplace(self, replacement_dictionary, stopping_block_patterns = [], dictionary_update_callback = None, page_title = None):
        soup = BeautifulSoup(self.contents, 'html.parser')
        self.queue = deque(soup.contents[0].contents)

        logging.info(f"Replacement Dictionary\n{replacement_dictionary}")

        boards = 0
        boards_with_metrics = 0

        total_items_committed = 0
        total_items_completed = 0
        total_items_planned_completed = 0
        total_commitment_predictability = 0

        pod_points_committed = 0
        pod_points_completed = 0
        pod_points_planned_completed = 0
        pod_commitment_predictability = 0

        checkSprintGoals = False
        if "[sprint-goal]" in replacement_dictionary:
            checkSprintGoals = True

        checkNextSprintGoals = False
        if "[next-sprint-goal]" in replacement_dictionary:
            checkNextSprintGoals = True

        while self.queue:
            block = self.queue.popleft()
            logging.info(f"Processing Block: {block}")

            try:
                self.queue.extendleft(block.contents[::-1])
                continue
            except AttributeError:
                logging.info("Block has no more children, end of the line")

            try:
                for pattern in stopping_block_patterns:
                    if re.match(pattern, block.string):
                        replacement_dictionary = dictionary_update_callback(block.string)

                        total_items_committed += int(replacement_dictionary['[items-committed]']) if '[items-committed]' in replacement_dictionary else 0
                        total_items_completed += int(replacement_dictionary['[items-completed]']) if '[items-completed]' in replacement_dictionary else 0
                        total_items_planned_completed += int(replacement_dictionary['[items-planned-completed]']) if '[items-planned-completed]' in replacement_dictionary else 0
                        total_commitment_predictability = f"{round(total_items_planned_completed / total_items_committed*100)}%" if total_items_committed > 0 else "N/A"

                        replacement_dictionary['[total-items-committed] items committed'] = str(total_items_committed)
                        replacement_dictionary['[total-items-completed]'] = str(total_items_completed)
                        replacement_dictionary['[total-items-planned-completed]'] = str(total_items_planned_completed)
                        replacement_dictionary['[total-commitment-predictability]'] = total_commitment_predictability

                        pod_points_committed += int(replacement_dictionary['[points-committed]']) if '[points-committed]' in replacement_dictionary else 0
                        pod_points_completed += int(replacement_dictionary['[points-completed]']) if '[points-completed]' in replacement_dictionary else 0
                        pod_points_planned_completed += int(replacement_dictionary['[points-planned-completed]']) if '[points-planned-completed]' in replacement_dictionary else 0
                        pod_commitment_predictability = f"{round(pod_points_planned_completed / pod_points_committed*100)}%" if pod_points_committed > 0 else "N/A"

                        replacement_dictionary['[pod-points-committed]'] = str(pod_points_committed)
                        replacement_dictionary['[pod-points-completed]'] = str(pod_points_completed)
                        replacement_dictionary['[pod-points-planned-completed]'] = str(pod_points_planned_completed)
                        replacement_dictionary['[pod-commitment-predictability]'] = pod_commitment_predictability

                        if block.string.startswith('[board '):
                            boards += 1
                            if '[points-committed]' in replacement_dictionary:
                                boards_with_metrics += 1
                            else:
                                # Shows up as a warning on the GitHub Actions run
                                print(f"::warning::No sprint metrics found for {block.string}")
                            for tag in BOARD_TAGS:
                                replacement_dictionary.setdefault(tag, 'N/A')

                        block.replace_with()
                        if "[next-sprint-goal]" in replacement_dictionary:
                            checkNextSprintGoals = True
                        if "[sprint-goal]" in replacement_dictionary:
                            checkSprintGoals = True
                        
                        logging.info(f"Replacement Dictionary\n{replacement_dictionary}")
                        continue

                if "[pod]" in block.string:
                    pod_points_committed = 0
                    pod_points_completed = 0
                    pod_points_planned_completed = 0
                    pod_commitment_predictability = 0
                    block.replace_with()
                    continue

                if checkSprintGoals and "[sprint-goal]" in block.string:
                    parent = block.parent
                    logging.info(f"Parent: {parent}")
                    list = soup.new_tag('ac:task-list')
                    try:
                        for goal in replacement_dictionary['[sprint-goal]'].split("\n"):
                            list_item = soup.new_tag('ac:task')
                            p_item = soup.new_tag('ac:task-status')
                            p_item.string = "incomplete"
                            list_item.append(p_item)
                            p_item = soup.new_tag('ac:task-body')
                            p_item.string = goal
                            list_item.append(p_item)
                            list.append(list_item)
                        parent.replace_with(list)
                    except (KeyError):
                        pass
                    continue

                if checkNextSprintGoals and "[next-sprint-goal]" in block.string:
                    parent = block.parent
                    logging.info(f"Parent: {parent}")
                    list = soup.new_tag('ul')
                    try:
                        for goal in replacement_dictionary['[next-sprint-goal]'].split("\n"):
                            list_item = soup.new_tag('li')
                            p_item = soup.new_tag('p')
                            p_item.string = goal
                            list_item.append(p_item)
                            list.append(list_item)
                        parent.replace_with(list)
                    except (KeyError):
                        pass    
                    continue

                link_match = re.search('\[.*\-link\]', block.string)

                if link_match:
                    # This is a link, so replace the whole block
                    logging.info(f"REPLACING {block.string} -> LINK")
                    parent = block.parent
                    logging.info(f"Parent: {parent}")
                    link = soup.new_tag('p')
                    link.append(BeautifulSoup(replacement_dictionary[link_match[0]], 'html.parser').contents[0])
                    logging.info(link)
                    parent.replace_with(link)
                    continue

                new_title = block.string

                for search, replace in replacement_dictionary.items():
                    new_title = new_title.replace(search, replace)

                if block.string != new_title:
                    logging.info(f"REPLACING {block.string} -> {new_title}")
                    block.string.replace_with(new_title)

            except AttributeError:
                logging.info("Block has no title, moving on")

        logging.info(f"------------------------\nSoup:\n{soup}\n------------------------")

        if boards and not boards_with_metrics:
            raise ScrumMasterJrError(f"No sprint metrics found for any of the {boards} boards on page {self.page_id}, so I didn't update it")

        self.page = self.__client.updatePage(self.page, page_title or self.page['title'], str(soup))
        return self.page
