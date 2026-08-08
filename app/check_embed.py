import numpy as np
from app.rag.embedder import embed_query, embed_passages

q = np.array(embed_query("gecə saatında şübhəli əməliyyat"))
docs = embed_passages([
    "Saat 00:00–05:00 arasında icra olunan əməliyyatlar əlavə yoxlamaya təqdim olunur",
    "Bravo Market supermarket zənciridir və gündəlik ərzaq satır",
])
for i, d in enumerate(docs):
    print(i, round(float(np.dot(q, np.array(d))), 4))