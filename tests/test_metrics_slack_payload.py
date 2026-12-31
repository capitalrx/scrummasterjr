from metrics_slack_payload import MAX_SECTION_LENGTH, buildPayload


def sectionTexts(payload):
    assert all(block['type'] == 'section' for block in payload['blocks'])
    return [block['text']['text'] for block in payload['blocks']]


def test_short_metrics_fit_in_one_section():
    texts = sectionTexts(buildPayload('Team A,1,2\nTeam B,3,4\n'))

    assert texts == ['Here are the latest Sprint Metrics!', '```Team A,1,2\nTeam B,3,4```']


def test_long_metrics_are_split_between_teams():
    lines = [f'Team {number},' + 'x' * 130 for number in range(50)]

    texts = sectionTexts(buildPayload('\n'.join(lines)))

    assert len(texts) > 2
    assert all(len(text) <= MAX_SECTION_LENGTH for text in texts)
    assert '\n'.join(text.strip('`') for text in texts[1:]).split('\n') == lines


def test_section_can_be_exactly_the_limit():
    text = 'x' * (MAX_SECTION_LENGTH - 6)

    assert [len(text) for text in sectionTexts(buildPayload(text))[1:]] == [MAX_SECTION_LENGTH]
    assert len(sectionTexts(buildPayload(text[:-1] + '\ny'))) == 3


def test_special_characters_are_escaped():
    assert sectionTexts(buildPayload('A & B,"<1>"'))[1] == '```A &amp; B,"&lt;1&gt;"```'
