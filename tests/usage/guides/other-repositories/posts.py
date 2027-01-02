from blog import Post, other, store

own = store.load()[Post]
theirs = other.load()[Post].where(lambda post: "python" in post.tags)

for post in [*own, *theirs]:
    print(post.title)
