"""Generate a synthetic but realistic zsh EXTENDED_HISTORY file for demos.

Deterministic (fixed seed) so the README output is reproducible:

    python samples/generate.py > samples/dev.zsh_history
"""

import random
from datetime import datetime, timedelta

# (weight, command) — a developer who lives in git, docker and kubectl.
COMMANDS = [
    (30, "git status"), (14, "git add -A"), (12, 'git commit -m "wip"'),
    (8, 'git commit -m "fix tests"'), (12, "git push origin main"), (10, "git pull --rebase"),
    (6, "git log --oneline --graph -20"), (7, "git diff --staged"), (5, "git checkout -b feature/search"),
    (9, "docker compose up -d"), (6, "docker compose logs -f api"), (5, "docker compose down"),
    (4, "docker ps -a"), (10, "kubectl get pods -n staging"), (5, "kubectl logs -f deploy/api -n staging"),
    (4, "kubectl describe pod api-7d9 -n staging"), (12, "ls -la"), (10, "cd ~/code/shop"),
    (6, "cd .."), (8, "make test"), (4, "make lint"), (6, "python -m pytest -q"),
    (5, "npm run dev"), (4, "npm install"), (3, "vim src/app.py"), (3, "code ."),
    (3, "grep -rn TODO src | wc -l"), (2, "ps aux | grep python | head"),
    (2, "history | awk '{print $2}' | sort | uniq -c | sort -rn | head"),
    (2, "sudo apt update && sudo apt upgrade -y"), (2, "export API_TOKEN=sk-demo-not-real"),
    (2, "curl -s localhost:8080/health | jq ."), (1, "ssh deploy@staging.internal"),
    (1, "tar -czf backup.tgz data/"), (2, "terraform plan -out tf.plan"),
]


def main() -> None:
    rng = random.Random(106)
    weights = [w for w, _ in COMMANDS]
    cmds = [c for _, c in COMMANDS]
    day = datetime(2026, 11, 2, 0, 0)  # a Monday
    for _ in range(21):
        weekend = day.weekday() >= 5
        n_sessions = rng.choice([0, 1]) if weekend else rng.choice([2, 3, 3, 4])
        starts = sorted(rng.choice([9, 10, 11, 13, 14, 15, 16, 21, 22]) for _ in range(n_sessions))
        for hour in starts:
            t = day.replace(hour=hour, minute=rng.randrange(60))
            for _ in range(rng.randint(8, 25)):
                t += timedelta(seconds=rng.randint(5, 240))
                cmd = rng.choices(cmds, weights)[0]
                print(f": {int(t.timestamp())}:{rng.randint(0, 3)};{cmd}")
        day += timedelta(days=1)


if __name__ == "__main__":
    main()
