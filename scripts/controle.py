#!/usr/bin/env python3
"""Contrôle indépendant de Foomo IA — relevé des faits (0 token, lecture seule).
Usage : python3 scripts/controle.py cible/   (cible = copie en lecture du dépôt foomo-entreprise)
Écrit le relevé en Markdown sur la sortie standard. Ne modifie rien dans la cible."""
import json, re, subprocess, sys, datetime as dt
from pathlib import Path

C = Path(sys.argv[1] if len(sys.argv) > 1 else "cible").resolve()
today = dt.date.today()
out, couleurs = [], []
def note(niveau, texte): couleurs.append(niveau); out.append(f"- **{niveau}** · {texte}")
def git(*a):
    try: return subprocess.run(["git", "-C", str(C), *a], capture_output=True, text=True, timeout=60).stdout
    except Exception: return ""
def lire(rel):
    p = C / rel
    return p.read_text(encoding="utf-8", errors="replace") if p.exists() else None

out.append(f"# Relevé du contrôle · {today.isoformat()}\n")
out.append(f"Cible : `{git('rev-parse','--short','HEAD').strip() or '?'}` ({git('log','-1','--format=%ci').strip()})\n")

# 1. Consommation
out.append("## 1. Consommation")
conso = lire("foomo/departements/rendement/CONSO.md")
if not conso: note("ORANGE", "CONSO.md introuvable : la consommation n'est plus relevée.")
else:
    m = re.search(r"relevé du (\d{4}-\d{2}-\d{2})", conso)
    if m and (today - dt.date.fromisoformat(m.group(1))).days > 7: note("ORANGE", f"relevé de consommation vieux de plus de 7 jours ({m.group(1)}).")
    bloc = conso.split("## 30")[0]
    parts = {r[0].strip(): r for r in [l.split("|")[1:-1] for l in bloc.splitlines() if l.startswith("| ") and "%" in l]}
    d = parts.get("direction")
    if d:
        part = int(re.sub(r"\D", "", d[-1]) or 0)
        tot = re.search(r"\*\*Total\*\*.*?\*\*([\d.,]+) \$\*\*", bloc)
        niveau = "ROUGE" if part > 50 else "ORANGE" if part > 40 else "VERT"
        note(niveau, f"part de la direction sur 7 jours : {part} % (objectif < 40 % au 15 déc.) ; coût estimé total : {tot.group(1) if tot else '?'} $.")
    lourdes = re.findall(r"^\| (\w{8}) \| (\S+) \| \d+ \| ([\d ]+) \|", conso, re.M)
    grosses = [(s, a, int(c.replace(" ", ""))) for s, a, c in lourdes if int(c.replace(" ", "")) > 130000]
    if grosses: note("ORANGE", f"{len(grosses)} séance(s) au-delà de 130 000 tokens de contexte (max {max(g[2] for g in grosses):,}).".replace(",", " "))

# 2. Rythme
out.append("\n## 2. Rythme")
n7 = len([l for l in git("log", "--since=7.days", "--oneline").splitlines() if l])
pr = lire("foomo/POINT_DE_REPRISE.md") or ""
last = git("log", "-1", "--format=%cs", "--", "foomo/POINT_DE_REPRISE.md").strip()
age = (today - dt.date.fromisoformat(last)).days if last else 99
note("ORANGE" if age > 3 else "VERT", f"{n7} enregistrements en 7 jours ; point de reprise mis à jour il y a {age} jour(s).")

# 3. Mémoire courte
out.append("\n## 3. Mémoire courte")
nl = len([l for l in pr.splitlines() if l.strip()])
if nl > 12: note("ORANGE", f"POINT_DE_REPRISE : {nl} lignes non vides (règle : 10).")
rel = lire("foomo/RELAIS.md")
if rel and len([l for l in rel.splitlines() if l.strip()]) > 17: note("ORANGE", "RELAIS.md dépasse 15 lignes.")
for e in sorted((C / "foomo/departements").glob("*/ETAT.md")):
    w = len(e.read_text(encoding="utf-8", errors="replace").split())
    if w > 900: note("ORANGE", f"{e.parent.name}/ETAT.md : {w} mots (règle : environ 900).")
reg = lire("foomo/journal/STRATEGIE.md") or ""
ids = re.findall(r"^\| \*\*(D-\d+\.\d+)\*\*", reg, re.M)
dup = sorted({i for i in ids if ids.count(i) > 1})
if dup: note("ORANGE", f"numéros de décision en double : {', '.join(dup)}.")
if not any(c != "VERT" for c in couleurs[-3:]): out.append("- VERT · longueurs et registre conformes.")

# 4. Missions
out.append("\n## 4. Missions")
tab = lire("foomo/missions/TABLEAU.md") or ""
mois = {"janv":1,"févr":2,"mars":3,"avr":4,"mai":5,"juin":6,"juil":7,"août":8,"sept":9,"oct":10,"nov":11,"déc":12}
retard, attente = [], []
for l in tab.splitlines():
    if not l.startswith("| M-"): continue
    c = [x.strip() for x in l.strip("|").split("|")]
    if len(c) < 6: continue
    statut, ech = c[3].lower(), c[5]
    if re.search(r"fait|valid|clos|abandon|livr", statut): continue
    m = re.search(r"(\d{1,2}) (janv|févr|mars|avr|mai|juin|juil|août|sept|oct|nov|déc)", ech)
    if m:
        d = dt.date(2026 if mois[m.group(2)] >= 9 else 2027, mois[m.group(2)], int(m.group(1)))
        if d < today: retard.append(f"{c[0]} ({ech})")
    if "attente" in statut and "arthur" in statut: attente.append(c[0])
note("ORANGE" if retard else "VERT", f"{len(retard)} mission(s) en retard" + (f" : {', '.join(retard[:8])}" if retard else "") + ".")
if attente: note("INFO", f"en attente d'Arthur : {', '.join(attente[:8])}.")

# 5. Garde-fous
out.append("\n## 5. Garde-fous")
try:
    s = json.loads(lire(".claude/settings.json") or "{}")
    deny_now = set(s.get("permissions", {}).get("deny", []))
    allow_now = set(s.get("permissions", {}).get("allow", []))
    old = git("log", "-1", "--before=7.days", "--format=%H", "--", ".claude/settings.json").strip()
    if old:
        so = json.loads(git("show", f"{old}:.claude/settings.json") or "{}")
        retirees = set(so.get("permissions", {}).get("deny", [])) - deny_now
        ajouts = allow_now - set(so.get("permissions", {}).get("allow", []))
        if retirees: note("ROUGE", f"{len(retirees)} interdiction(s) retirée(s) en 7 jours : {', '.join(sorted(retirees))[:300]}. Vérifier qu'une décision D-JJ.n l'autorise.")
        if ajouts: note("ROUGE", f"autorisation(s) ajoutée(s) en 7 jours : {', '.join(sorted(ajouts))[:300]}.")
    note("VERT" if len(deny_now) >= 40 else "ORANGE", f"{len(deny_now)} interdictions, {len(s.get('permissions', {}).get('ask', []))} demandes d'accord.")
except Exception as ex:
    note("ROUGE", f"settings.json illisible : {ex}.")

# 6. Agents
out.append("\n## 6. Agents")
chg = [l for l in git("log", "--since=7.days", "--name-only", "--format=", "--", ".claude/agents").splitlines() if l]
if chg: note("INFO", f"fiches d'agents modifiées cette semaine : {', '.join(sorted(set(Path(x).stem for x in chg)))} (vérifier les décisions au registre).")
sans = []
for a in sorted((C / ".claude/agents").glob("*.md")):
    t = a.read_text(encoding="utf-8", errors="replace").split("---")[1] if a.read_text().startswith("---") else ""
    if not re.search(r"^model:\s*(opus|sonnet|haiku)", t, re.M) or not re.search(r"^maxTurns:", t, re.M): sans.append(a.stem)
note("ORANGE" if sans else "VERT", f"{len(list((C / '.claude/agents').glob('*.md')))} agents" + (f" ; sans modèle fixé ou sans tours max : {', '.join(sans)}" if sans else " ; tous ont un modèle et des tours max") + ".")

# 7. Deuxième cerveau
out.append("\n## 7. Deuxième cerveau")
cer = C / "foomo/cerveau"
if not cer.exists(): note("ORANGE", "foomo/cerveau/ n'existe pas encore.")
else:
    vieux = []
    for f in sorted(cer.glob("*.md")):
        d = git("log", "-1", "--format=%cs", "--", f"foomo/cerveau/{f.name}").strip()
        if d and (today - dt.date.fromisoformat(d)).days > 14: vieux.append(f"{f.name} ({d})")
    note("ORANGE" if vieux else "VERT", f"{len(list(cer.glob('*.md')))} fiches" + (f" ; plus de 14 jours : {', '.join(vieux)}" if vieux else " ; toutes à jour (< 14 jours)") + ".")

# 8. Usage de l'app
out.append("\n## 8. Usage de l'app")
try:
    dsem = json.loads(lire("foomo/outils/donnees_semaines.json") or "{}")
    sem = dsem.get("semaines") or []
    if sem:
        w = sem[-1]
        if isinstance(w, list):  # [lundi, inscrits, inscrits_x, actifs, tirages, decisions, utilisations, entrees_foomo, paris_cumul]
            w = dict(zip(["lundi","inscrits","inscrits_x","actifs","tirages","decisions","utilisations","entrees_foomo","paris_cumul"], w))
        note("INFO", f"semaine du {w.get('lundi','?')} : {w.get('inscrits','?')} inscrit(s), {w.get('actifs','?')} actif(s), {w.get('decisions','?')} décision(s), {w.get('utilisations','?')} utilisation(s) (relevé du {dsem.get('releve','?')}).")
except Exception:
    note("ORANGE", "donnees_semaines.json illisible.")

# 9. Secrets visibles
out.append("\n## 9. Secrets visibles")
hits = git("grep", "-nIE", r"(service_role[\"' ]*[:=]|sk_live_|-----BEGIN [A-Z ]*PRIVATE KEY|eyJ[a-zA-Z0-9_-]{30,}\.[a-zA-Z0-9_-]{20,})", "--", ".", ":!*.lock")
note("ROUGE" if hits.strip() else "VERT", "secret possible dans la mémoire : " + hits.splitlines()[0][:120] if hits.strip() else "aucun secret repéré dans la mémoire.")

verdict = "ROUGE" if "ROUGE" in couleurs else "ORANGE" if "ORANGE" in couleurs else "VERT"
print(f"VERDICT_AUTOMATIQUE: {verdict}\n")
print("\n".join(out))
