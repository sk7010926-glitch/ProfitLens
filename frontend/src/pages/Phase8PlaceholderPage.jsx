import { Link } from "react-router-dom";
import { Alert, Badge, Button, Card } from "../components/ui/index.js";
import { useDataset } from "../context/DatasetContext.jsx";
import { useFilters } from "../context/FilterContext.jsx";
import { formatNumber } from "../utils/formatters.js";

export default function Phase8PlaceholderPage({ section }) {
  const { activeDataset } = useDataset();
  const { duplicateMode } = useFilters();

  const isDashboard = section === "dashboard";
  const title = isDashboard ? "Analytics Dashboard" : "Loss & Product Inspector";

  return (
    <div className="pl-stack-lg">
      <div className="pl-page-header">
        <div>
          <h1 className="pl-page-title">{title}</h1>
          <p className="pl-page-subtitle">
            {isDashboard
              ? "Executive KPI cards, trends, and category/region/discount analytics."
              : "Server-paginated loss-making lines, net loss orders, and (Product ID, Name) explorer."}
          </p>
        </div>
        <Badge tone="info">Scheduled for Phase 8</Badge>
      </div>

      <Card
        title={`${title} — Scheduled for Development Phase 8`}
        subtitle="Phase 7 delivers authentication, Dataset & Quality Hub, error report pagination, and cleaning summaries."
      >
        <div className="pl-stack-md">
          {activeDataset ? (
            <Alert tone="info" title="Active Cleaned Dataset Ready">
              <p style={{ margin: 0 }}>
                <strong>{activeDataset.display_name}</strong> ({formatNumber(activeDataset.row_count)}{" "}
                cleaned rows, status <strong>{activeDataset.validation_status}</strong>, duplicate
                filter mode: <strong>{duplicateMode === "exclude" ? "Exclude flagged" : "Include flagged"}</strong>).
                Interactive charts, KPIs, and inspector tables will connect directly to this session
                in Phase 8.
              </p>
            </Alert>
          ) : (
            <Alert tone="warn" title="No Dataset Loaded">
              <p style={{ margin: 0 }}>
                Load the built-in Sample Superstore dataset or upload a retail order-line CSV from
                the Dataset Hub first.
              </p>
            </Alert>
          )}

          <div className="pl-row-wrap">
            <Link to="/dataset">
              <Button>Go to Dataset &amp; Quality Hub</Button>
            </Link>
            <Link to="/profile">
              <Button variant="secondary">Manage Profile</Button>
            </Link>
          </div>
        </div>
      </Card>
    </div>
  );
}
