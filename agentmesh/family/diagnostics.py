from agentmesh import poses

from .probe import contacts


def diagnose(geo):
    body = geo["Body"]
    triangles = [
        f
        for f, label in zip(body["faces"], body["regions"], strict=True)
        if label == "body"
    ]

    def collisions(obj, points):
        _, pairs = contacts(points, triangles)
        return sum(
            all(
                (points[u] - points[v]) @ (points[u] - points[v]) > 1e-12
                for u in triangles[i]
                for v in triangles[j]
            )
            for i, j in pairs
        )

    results = poses.check(None, collisions)
    return dict(
        policy="diagnostic",
        failed=[k for k, v in results.items() if not v["passed"]],
        cases=results,
    )
