"""Patch pkasolver's GINpKa to match its shipped checkpoints.

The shipped weights were trained with PyG 2.0.x, whose GIN used an
MLP of Linear -> BatchNorm1d -> ReLU -> Linear per conv layer and a
final Linear (`lin`) after the convs. Upstream's "version-independent"
GINpKa drops the BatchNorm and the final Linear, so the checkpoints
fail to load. This rewrites the class to the PyG 2.0.x layout.

Usage: python scripts/pkasolver_gin_patch.py <path to ml_architecture.py>
"""

import re
import sys
from pathlib import Path

NEW_CLASS = '''class GINpKa(torch.nn.Module):
    """GIN matching the PyG 2.0.x layout the shipped checkpoints use."""

    def __init__(
        self,
        in_channels: int,
        hidden_channels: int,
        num_layers: int,
        out_channels: int,
        dropout: float,
    ):
        super().__init__()
        torch.manual_seed(SEED)

        self.dropout = dropout
        self.out_channels = out_channels

        convs = []
        for i in range(num_layers):
            in_ch = in_channels if i == 0 else hidden_channels
            nn = Sequential(
                Linear(in_ch, hidden_channels),
                torch.nn.BatchNorm1d(hidden_channels),
                ReLU(inplace=True),
                Linear(hidden_channels, hidden_channels),
            )
            convs.append(GINConv(nn))
        self.convs = ModuleList(convs)
        self.lin = Linear(hidden_channels, out_channels)

        self.checkpoint = {
            "epoch": 0,
            "optimizer_state_dict": "",
            "best_loss": (100, -1, -1),
            "best_states": {},
            "progress_table": {"epoch": [], "train_loss": [], "validation_loss": []},
        }

    def forward(self, x, edge_index):
        for conv in self.convs:
            x = conv(x, edge_index)
            x = F.relu(x)
            x = F.dropout(x, p=self.dropout, training=self.training)
        return self.lin(x)

    @staticmethod
    def _return_lin('''


def main() -> None:
    """Rewrite GINpKa in the given ml_architecture.py in place."""
    path = sys.argv[1]
    src = Path(path).read_text()
    pattern = r"class GINpKa\(torch\.nn\.Module\):.*?    @staticmethod\n    def _return_lin\("
    patched, n = re.subn(pattern, NEW_CLASS, src, count=1, flags=re.S)
    if n != 1:
        sys.exit("GINpKa class not found; upstream changed, update the patch")
    Path(path).write_text(patched)


if __name__ == "__main__":
    main()
