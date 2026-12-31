import json, sys

# Slack rejects the whole message (invalid_blocks) if a section's text is longer than this
MAX_SECTION_LENGTH = 3000
CODE_FENCE = '```'


def escape(text):
    """Slack needs these three characters escaped in message text"""
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def buildPayload(metrics):
    """Splits the metrics into as many Slack sections as they need, without breaking up a team's line

    Args:
        metrics: string - one line of comma separated metrics per team

    Returns:
        dictionary - the payload for a Slack webhook
    """
    max_chunk = MAX_SECTION_LENGTH - 2 * len(CODE_FENCE)

    chunks = []
    for line in metrics.splitlines():
        line = escape(line.strip())
        if not line:
            continue
        if chunks and len(chunks[-1]) + 1 + len(line) <= max_chunk:
            chunks[-1] += '\n' + line
        else:
            chunks.append(line)

    texts = ['Here are the latest Sprint Metrics!'] + [f'{CODE_FENCE}{chunk}{CODE_FENCE}' for chunk in chunks]
    return {'blocks': [{'type': 'section', 'text': {'type': 'mrkdwn', 'text': text}} for text in texts]}


if __name__ == '__main__':
    metrics_path, payload_path = sys.argv[1:3]

    with open(metrics_path) as metrics_file:
        metrics = metrics_file.read()
    if not metrics.strip():
        sys.exit(f"{metrics_path} is empty, no team has metrics to post")

    with open(payload_path, 'w') as payload_file:
        json.dump(buildPayload(metrics), payload_file)
