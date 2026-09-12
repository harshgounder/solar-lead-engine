PYTHON ?= /tmp/rival-venv/bin/python

.PHONY: check test budget hygiene hygiene-text backend-gone

check: test budget hygiene

test:
	$(PYTHON) -m pytest -q

budget:
	$(PYTHON) tools/budget.py

# The hygiene sweep. Every tracked text file, plus untracked-not-ignored
# files, is checked for em dashes, en dashes and AI-tell words. The two
# dashes are looked up by code point, and the AI-tell list is stored
# reversed, so this gate's own source stays clean and cannot flag itself.
hygiene: hygiene-text backend-gone

hygiene-text:
	@$(PYTHON) -c "import subprocess,sys,pathlib; root=pathlib.Path('.'); names=[n for n in subprocess.run(['git','ls-files','--cached','--others','--exclude-standard'],capture_output=True,text=True).stdout.splitlines() if n.strip()]; exts={'.py','.js','.html','.json','.md','.txt','.ini','.cfg'}; texts=[root/n for n in names if (root/n).is_file() and ((root/n).name=='Makefile' or (root/n).suffix.lower() in exts)]; read=lambda p: p.read_text(encoding='utf-8',errors='ignore'); em=chr(0x2014); en=chr(0x2013); rev=['evled','yrtsepat','tnematset','gniltsub','tnarbiv','sselmaes','egarevel','latovip','laicurc','erocsrednu','mlaer','epacsdnal','esacwohs','stsaob','suolucitem','etacirtni','dairym','arohtelp','ezilitu','tnuomarap','krabme','enilmaerts','ygrenys','citsiloh','evitamrofsnart','gnikaerbdnuorg','detecafitlum','decnaun','dnuoforp','etanoser','rewopme','evitavonni','etagivan','kcolnu','ssenrah','evisneherpmoc']; tells=[w[::-1] for w in rev]; hits=[('em dash in %s' % p) for p in texts if em in read(p)]; hits+=[('en dash in %s' % p) for p in texts if en in read(p)]; hits+=[('ai tell word in %s' % p) for p in texts if any(w in read(p).lower() for w in tells)]; [print(h) for h in hits]; print('HYGIENE FAILED' if hits else 'no em dashes, no en dashes, no ai tell words'); sys.exit(1 if hits else 0)"

backend-gone:
	@test ! -d backend/app && echo "backend/app is gone"
