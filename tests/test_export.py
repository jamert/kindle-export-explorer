from pathlib import Path

from kindle_export_explorer.export import normalize_sharded_path


def test_normalize_sharded_path_only_collapses_real_shard_groups(
    tmp_path: Path,
) -> None:
    shards = tmp_path / "Digital.Content.Ownership"
    shards.mkdir()
    first = shards / "Digital.Content.Ownership.1.json"
    second = shards / "Digital.Content.Ownership.2.json"
    first.touch()
    second.touch()

    versioned = tmp_path / "dataset" / "CustomerGenres.17.42.csv"
    versioned.parent.mkdir()
    versioned.touch()

    assert normalize_sharded_path(tmp_path, first) == (
        "Digital.Content.Ownership/shard.json"
    )
    assert normalize_sharded_path(tmp_path, second) == (
        "Digital.Content.Ownership/shard.json"
    )
    assert normalize_sharded_path(tmp_path, versioned) == (
        "dataset/CustomerGenres.17.42.csv"
    )

    datasets = tmp_path / "datasets"
    partition_paths: list[Path] = []
    versions = (f"{major}.{minor}" for major, minor in zip(range(3), range(10, 13)))
    for version in versions:
        directory = datasets / f"CustomerAuthor.{version}"
        directory.mkdir(parents=True)
        partition = directory / f"CustomerAuthor.{version}.csv"
        partition.touch()
        partition_paths.append(partition)
    for partition in partition_paths:
        assert normalize_sharded_path(tmp_path, partition) == (
            "datasets/CustomerAuthor.*/*.csv"
        )
