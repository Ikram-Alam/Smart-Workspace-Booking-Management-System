"""Composite Pattern: workspace tree (Building > Floor > Desk/Room/...).

Problem: Buildings, floors, desks, rooms, offices, and halls need one consistent
way to report capacity and units. Used by workspace pages and the admin tree.
"""
from abc import ABC, abstractmethod


class WorkspaceComponent(ABC):
    def __init__(self, node):
        self.node = node

    @property
    def name(self) -> str:
        return self.node.name

    @abstractmethod
    def total_capacity(self) -> int:
        ...

    @abstractmethod
    def count_units(self) -> int:
        ...

    @abstractmethod
    def describe(self, indent=0) -> list[str]:
        ...

    def is_bookable(self) -> bool:
        return False

    def total_hourly_revenue(self) -> float:
        return 0


class WorkspaceLeaf(WorkspaceComponent):
    def total_capacity(self) -> int:
        return self.node.capacity

    def count_units(self) -> int:
        return 1

    def is_bookable(self) -> bool:
        return True

    def total_hourly_revenue(self) -> float:
        return self.node.price if self.node.price_unit == "hour" else 0

    def describe(self, indent=0) -> list[str]:
        return [
            f"{'  ' * indent}- {self.name} "
            f"(cap {self.node.capacity}, PKR {self.node.price:,}/{self.node.price_unit})"
        ]


class WorkspaceGroup(WorkspaceComponent):
    def __init__(self, node):
        super().__init__(node)
        self.children: list[WorkspaceComponent] = []

    def add(self, component: WorkspaceComponent) -> None:
        self.children.append(component)

    def total_capacity(self) -> int:
        return sum(child.total_capacity() for child in self.children)

    def count_units(self) -> int:
        return sum(child.count_units() for child in self.children)

    def total_hourly_revenue(self) -> float:
        return sum(child.total_hourly_revenue() for child in self.children)

    def describe(self, indent=0) -> list[str]:
        lines = [
            f"{'  ' * indent}+ {self.name} "
            f"[{self.count_units()} units, cap {self.total_capacity()}, "
            f"PKR {self.total_hourly_revenue():,.0f}/hour]"
        ]
        for child in self.children:
            lines += child.describe(indent + 1)
        return lines


def build_tree(nodes) -> WorkspaceComponent:
    """Build a composite tree from a flat list of workspace-node rows."""
    components = {
        node.id: (
            WorkspaceGroup(node)
            if node.node_type in ("building", "floor")
            else WorkspaceLeaf(node)
        )
        for node in nodes
    }
    root = None
    for node in nodes:
        if node.parent_id:
            components[node.parent_id].add(components[node.id])
        else:
            root = components[node.id]
    return root


def path_of(node, by_id) -> str:
    parts = []
    while node:
        parts.append(node.name)
        node = by_id.get(node.parent_id)
    return " > ".join(reversed(parts))
