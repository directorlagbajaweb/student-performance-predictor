# Deploying to PythonAnywhere (free account)

This guide puts the Student Performance Predictor online at
**https://sppperformancepredictor.pythonanywhere.com**.

- Username: `SPPperformancepredictor`
- Project folder: `/home/SPPperformancepredictor/student-performance-predictor`
- Virtualenv: `/home/SPPperformancepredictor/.virtualenvs/spp-venv`

Type each command exactly as shown. Lines starting with `#` are notes, not commands.

---

## 1. Get the code

1. Log in to PythonAnywhere and open the **Consoles** tab.
2. Under "Start a new console", click **Bash**.
3. Run:

```bash
cd ~
git clone --branch v2-model-upgrade https://github.com/directorlagbajaweb/student-performance-predictor.git
cd ~/student-performance-predictor
```

## 2. Create the virtualenv and install packages

The free account has only 512 MB of disk. The packages use about 320 MB, so
always install with `--no-cache-dir`; this stops pip from keeping extra copies.

```bash
mkvirtualenv --python=/usr/bin/python3.13 spp-venv
# Your prompt now starts with (spp-venv). If you open a new console later,
# run "workon spp-venv" to switch it on again.

cd ~/student-performance-predictor
pip install --no-cache-dir -r requirements.txt
```

Check how much disk you are using:

```bash
du -sh ~ ~/.virtualenvs ~/.cache 2>/dev/null
rm -rf ~/.cache/pip
```

The total for `~` should be well under 512 MB. You can also see your usage on the
**Account** page, on its **File storage** line.

## 3. Create the `.env` file

The `.env` file holds the secret settings. It is never stored in git. This
command creates it with a freshly generated SECRET_KEY:

```bash
cd ~/student-performance-predictor
cat > .env <<EOF
SECRET_KEY=$(python -c "import secrets; print(secrets.token_urlsafe(50))")
DEBUG=False
ALLOWED_HOSTS=sppperformancepredictor.pythonanywhere.com
CSRF_TRUSTED_ORIGINS=https://sppperformancepredictor.pythonanywhere.com
SECURE_HSTS_SECONDS=3600
EOF
cat .env
```

If you only need a new key on its own, run:
`python -c "import secrets; print(secrets.token_urlsafe(50))"`

See `.env.example` for what each setting means.

## 4. Build the models, database and static files

Run these one at a time, still inside `~/student-performance-predictor`:

```bash
python ml/train.py
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py seed_demo
```

- `ml/train.py` rebuilds the model files with the server's own Python and
  package versions. Files built on your laptop (Python 3.14) may not load here.
  It takes a minute or two.
- `migrate` creates the SQLite database (`db.sqlite3`).
- `collectstatic` copies CSS and JavaScript into the `staticfiles` folder.
- `seed_demo` adds demo users and data. When it finishes, it prints the demo logins.

## 5. Set up the web app

1. Open the **Web** tab and click **Add a new web app**, then **Next**.
2. Choose **Manual configuration**. Do not choose "Django".
3. Choose **Python 3.13**, then **Next**.

On the web app's settings page, fill in:

**Code section**

- Source code: `/home/SPPperformancepredictor/student-performance-predictor`
- Working directory: `/home/SPPperformancepredictor/student-performance-predictor`

**Virtualenv section**

- Enter: `/home/SPPperformancepredictor/.virtualenvs/spp-venv`

**WSGI configuration file**

Click the link that looks like
`/var/www/sppperformancepredictor_pythonanywhere_com_wsgi.py`. Delete
**everything** in the file, paste the following, then click **Save**:

```python
import os
import sys

# Folder that contains manage.py
path = "/home/SPPperformancepredictor/student-performance-predictor"
if path not in sys.path:
    sys.path.insert(0, path)

os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"

from django.core.wsgi import get_wsgi_application

application = get_wsgi_application()
```

You don't load the `.env` file here; `config/settings.py` loads it for you.

**Static files section**

Add one entry:

| URL        | Directory                                                         |
|------------|-------------------------------------------------------------------|
| `/static/` | `/home/SPPperformancepredictor/student-performance-predictor/staticfiles` |

**Security section**

- Turn **Force HTTPS** on.

## 6. Reload and test

1. At the top of the Web tab, click the green **Reload** button.
2. Open https://sppperformancepredictor.pythonanywhere.com
3. Check that the page has its normal styling, then log in with one of the demo
   accounts that `seed_demo` printed and try a prediction.

## 7. Keep the free site running

Free web apps are switched off if you don't renew them. The Web tab shows the
date your site will be disabled. Before that date, log in, open the **Web** tab
and click the **"Run until … from today"** button. Put a reminder in your calendar.

## 8. Updating the site later

When new code is pushed to the `v2-model-upgrade` branch, open a Bash console and run:

```bash
workon spp-venv
cd ~/student-performance-predictor

# Throw away the model files built on the server so git can update cleanly
git checkout -- ml/
git pull

# Only needed if requirements.txt changed
pip install --no-cache-dir -r requirements.txt

# Rebuild the models for the server (always, because git pull brings back laptop-built files)
python ml/train.py

python manage.py migrate
python manage.py collectstatic --noinput
```

Then click **Reload** on the Web tab.

## 9. If something goes wrong

On the **Web** tab, in the **Log files** section, open the **error log**:
`/var/log/sppperformancepredictor.pythonanywhere.com.error.log`.
The newest error is at the bottom. The **server log** next to it can also help.
After any fix, click **Reload**.

| What you see | What to check |
|---|---|
| "Something went wrong" / error page | The error log. |
| `SECRET_KEY is not set` | `.env` is missing, or isn't in `~/student-performance-predictor`. |
| `Bad Request (400)` or `DisallowedHost` | `ALLOWED_HOSTS` in `.env` must be exactly `sppperformancepredictor.pythonanywhere.com`. |
| `403 Forbidden` / CSRF error when submitting a form | `CSRF_TRUSTED_ORIGINS` in `.env` must be `https://sppperformancepredictor.pythonanywhere.com`. |
| Page has no styling | Run `collectstatic` again, then check the `/static/` mapping path in step 5. |
| `ModuleNotFoundError: No module named 'django'` | The virtualenv path in the Web tab is wrong, or step 2 didn't finish. |
| Errors about loading `.joblib` model files | Run `python ml/train.py` again in the virtualenv, then Reload. |
| `Disk quota exceeded` | Run `rm -rf ~/.cache/pip` and check usage with `du -sh ~/* ~/.[a-z]*`. |

Free accounts also have a daily CPU limit. Training (`ml/train.py`, or the
admin "Retrain" button) uses a lot of it, so avoid retraining many times in one day.
