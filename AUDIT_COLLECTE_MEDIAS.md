# Audit collecte et médias — 29 novembre 2026
Base 61ee5ed. Contrôle ciblé des collecteurs BD/Manga/Comics et des caches photographiques.
- Les trois pipelines peuvent prendre une couverture locale sans décodage complet : validation mutualisée des PNG, écriture atomique, limites de pixels avant décodage.
- Le catalogue Bédé.fr utilisait novembre 2026 en dur ; dates calculées à Paris. Évite une nouvelle lecture de la page de ventes lorsqu'un index est déjà disponible.
- Le classement de candidats pouvait masquer une ambiguïté derrière une répétition de la même URL ; déduplication et contrôle de toutes les alternatives proches.
- Les JSON d'anecdotes étaient écrits directement ; remplacement atomique. Une preuve photo invalide ou une recherche corrompue est reconstruite à partir des sources, jamais acceptée comme valide.
- Une session HTTP commune aux replis photographiques limite les connexions répétées. Aucun changement des sources admissibles, de l'identité des livres, du calendrier ni des médias déjà publics.
- Tests de panne simulée : fichier tronqué, preuve non décodable, cache recherche corrompu, concurrence de couvertures et changement d'année. Aucun appel Buffer.
Limites : un PNG valide ne prouve pas à lui seul l'identité bibliographique; les contrôles historiques des sources restent requis. Les autres modules de diagnostic, les workflows et les temps de traitement réels restent à auditer. Ne pas effacer les médias publics ni les preuves historiques. Fusion après CI verte.
