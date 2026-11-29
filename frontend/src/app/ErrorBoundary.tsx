import { Component, type ErrorInfo, type ReactNode } from "react";

type State = { hasError: boolean; message: string };

export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { hasError: false, message: "" };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, message: error.message };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("CareCardLabs render error", error, info);
  }

  render() {
    if (!this.state.hasError) return this.props.children;
    return (
      <main id="top" className="content" style={{ maxWidth: 720, margin: "48px auto" }}>
        <div className="card">
          <p className="eyebrow">Application error</p>
          <h1 style={{ marginTop: 8 }}>The screen could not load</h1>
          <p className="lede" style={{ marginTop: 8 }}>{this.state.message}</p>
          <div className="btn-row" style={{ marginTop: 24 }}>
            <button className="btn btn-primary" onClick={() => window.location.reload()}>
              Reload the app
            </button>
          </div>
        </div>
      </main>
    );
  }
}
