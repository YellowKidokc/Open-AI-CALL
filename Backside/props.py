from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Prop:
    number: int
    prompt: str
    template: str

    def instructions(self):
        if not self.template:
            return self.prompt
        return (self.prompt + '\n\nFill in this blank output template. Keep its layout. '
                'Return only the filled template.\n' + self.template)


def load_props(folder):
    result = {}
    for path in folder.iterdir():
        if not path.is_dir() or not path.name.isdecimal():
            continue
        n = int(path.name)
        if not 1 <= n <= 20 or n in result:
            raise ValueError(f'Use unique folder numbers from 01 to 20 in {folder}')
        prompt = (path / 'prompt.txt').read_text(encoding='utf-8-sig').strip()
        template = (path / 'template.txt').read_text(encoding='utf-8-sig').strip()
        if not prompt:
            raise ValueError(f'Empty prompt in {path}')
        result[n] = Prop(n, prompt, template)
    if not result:
        raise ValueError(f'No numbered prompts in {folder}')
    return result


def select(props, choice):
    numbers = set(props) if choice.lower() == 'all' else {
        int(part) for part in choice.replace(',', ' ').split()}
    if not numbers or not numbers.issubset(props):
        raise ValueError('Select available numbers.')
    return [props[n] for n in sorted(numbers)]


def expand(batches, props):
    # Finish each selected format before starting the next in this batch.
    for batch in batches:
        for prop in props:
            yield replace(batch, label=f'{batch.label} / {prop.number:02}',
                          jobs=[replace(job, prop=prop, extra=[]) for job in batch.jobs])
