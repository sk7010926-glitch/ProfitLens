import { Component } from "react";
import { Alert, Button } from "../ui/index.js";

export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  render() {
    if (this.state.hasError) {
      return (
        <main className="pl-auth-shell">
          <div className="pl-auth-card">
            <Alert tone="error" title="Something went wrong">
              <p style={{ margin: 0 }}>
                An unexpected interface error occurred. Your server-side data remains intact.
              </p>
            </Alert>
            <div style={{ marginTop: 16 }}>
              <Button onClick={() => window.location.assign("/dataset")}>Return to Dataset Hub</Button>
            </div>
          </div>
        </main>
      );
    }
    return this.props.children;
  }
}
