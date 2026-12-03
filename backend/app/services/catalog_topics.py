"""Broad editorial topics derived from the headline and series of each publication."""
import re

TOPICS = {"community": "社区与活动", "support": "长期支持", "updates": "维护与更新",
          "releases": "软件发行", "climate": "气候与环境", "biology": "生命科学", "research": "科学研究"}


def topic_for(provider, title):
    if provider == "plos-climate":
        return "climate"
    if provider in ("plos-biology", "elife"):
        return "biology"
    if provider in ("plos-one", "plos-medicine"):
        return "research"
    headline = title.casefold()
    if re.search(r"debconf|conference|conferencia|conférence|community|projektleiter|leader|election|trauer|mourn|конферен|конкурс", headline):
        return "community"
    if re.search(r"\blts\b|end.of.life|long.term|longue durée|largo plazo|långtid|langetermijn|langzeit|lungo termine|suivi|ondersteuning|장기 지원", headline):
        return "support"
    if re.search(r"\b\d+\.\d+\b|security|sécurité|seguridad|sicherheit|sicurezza|segurança|beveilig|säkerhet|ασφάλ|보안", headline):
        return "updates"
    if re.search(r"debian\s*(gnu/linux\s*)?\d+|데비안\s*\d", headline):
        return "releases"
    return "community"
