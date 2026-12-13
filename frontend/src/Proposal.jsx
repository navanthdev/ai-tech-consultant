import React from "react";
import { Printer, Download, ShieldCheck } from "lucide-react";
import "./proposal.css";

function formatLabel(key) {
    return key
        .replace(/_/g, " ")
        .replace(/\b\w/g, c => c.toUpperCase());
}

function Content({ value }) {
    if (value == null) return <span>Not specified</span>;

    if (Array.isArray(value)) {
        if (!value.length) return <p>None specified.</p>;

        return (
            <ul>
                {value.map((item, i) => (
                    <li key={i}>
                        <Content value={item} />
                    </li>
                ))}
            </ul>
        );
    }

    if (typeof value === "object") {
        return (
            <div>
                {Object.entries(value).map(([key, item]) => (
                    <div className="proposal-field" key={key}>
                        <strong>{formatLabel(key)}</strong>
                        <Content value={item} />
                    </div>
                ))}
            </div>
        );
    }

    return <span>{String(value)}</span>;
}

export default function Proposal({ data, projectName }) {
    if (!data || data.approval_status !== "approved") {
        return null;
    }

    const quote = data.additional_work_quote;

    const money = value =>
        value == null
            ? "Not configured"
            : new Intl.NumberFormat("en-IN", {
                style: "currency",
                currency: quote?.currency || "INR"
            }).format(value);

    function downloadJson() {
        const blob = new Blob(
            [JSON.stringify(data, null, 2)],
            { type: "application/json" }
        );

        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");

        link.href = url;
        link.download = "approved-proposal.json";
        link.click();

        setTimeout(() => URL.revokeObjectURL(url), 1000);
    }

    function printProposal() {
        document.body.classList.add("printing-proposal");

        try {
            window.print();
        } finally {
            document.body.classList.remove("printing-proposal");
        }
    }

    const excluded = [
        "title",
        "project_name",
        "approval_status",
        "approved_by",
        "approved_at",
        "additional_work_quote"
    ];

    return (
        <div className="proposal-workspace">

            <div className="toolbar">
                <button onClick={printProposal}>
                    <Printer size={18} />
                    Download PDF / Print
                </button>

                <button
                    className="secondary"
                    onClick={downloadJson}
                >
                    <Download size={18} />
                    Export JSON
                </button>
            </div>

            <article id="client-proposal">

                <div className="proposal-brand">
                    AI TECH CONSULTANT
                </div>

                <div className="proposal-cover">
                    <div className="proposal-eyebrow">
                        TECHNOLOGY CONSULTING
                    </div>

                    <h1>
                        {data.title ||
                         projectName ||
                         "Project Proposal"}
                    </h1>

                    <p>
                        Project scope, implementation strategy
                        and estimated delivery effort.
                    </p>

                    <div className="proposal-approved">
                        <ShieldCheck size={18} />
                        Approved for release
                    </div>
                </div>

                {Object.entries(data)
                    .filter(([key]) => !excluded.includes(key))
                    .map(([key, value]) => (
                        <div className="proposal-section" key={key}>
                            <h2>{formatLabel(key)}</h2>
                            <Content value={value} />
                        </div>
                    ))}

                {quote && (
                    <div className="proposal-section">
                        <h2>Additional Work Quotation</h2>

                        <div className="proposal-price">
                            <small>Estimated quotation</small>
                            <h1>{money(quote.estimated_amount)}</h1>
                            <p>
                                Status: {formatLabel(
                                    quote.approval_status ||
                                    "pending_approval"
                                )}
                            </p>
                        </div>

                        <table>
                            <tbody>
                                <tr>
                                    <td>Base estimated effort</td>
                                    <td>{quote.total_estimated_hours} hrs</td>
                                </tr>
                                <tr>
                                    <td>Contingency buffer</td>
                                    <td>{quote.buffer_hours} hrs</td>
                                </tr>
                                <tr>
                                    <td>Total additional effort</td>
                                    <td>{quote.total_hours_with_buffer} hrs</td>
                                </tr>
                                <tr>
                                    <td>Hourly rate</td>
                                    <td>{money(quote.hourly_rate)}</td>
                                </tr>
                                <tr>
                                    <td>Estimated amount</td>
                                    <td>{money(quote.estimated_amount)}</td>
                                </tr>
                            </tbody>
                        </table>

                        <h3>Additional requirements</h3>
                        <Content value={quote.features} />

                        <h3>Developer tasks</h3>

                        <table>
                            <thead>
                                <tr>
                                    <th>Task</th>
                                    <th>Role</th>
                                    <th>Hours</th>
                                </tr>
                            </thead>

                            <tbody>
                                {quote.tasks?.map((task, i) => (
                                    <tr key={task.task_id || i}>
                                        <td>{task.title}</td>
                                        <td>{task.assigned_role}</td>
                                        <td>{task.estimated_hours}</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>

                        <h3>Quotation assumptions</h3>
                        <Content value={quote.assumptions} />

                        <p className="proposal-disclaimer">
                            This quotation is preliminary.
                            Additional work requires separate
                            confirmation. Check for overlapping
                            effort before combining estimates.
                        </p>
                    </div>
                )}

                <div className="proposal-section">
                    <h2>Approval record</h2>

                    <p>
                        <strong>Reviewed by:</strong>{" "}
                        {data.approved_by || "Not specified"}
                    </p>

                    <p>
                        <strong>Approval date:</strong>{" "}
                        {data.approved_at
                            ? new Date(data.approved_at)
                                .toLocaleString("en-IN")
                            : "Not specified"}
                    </p>

                    <p>
                        <strong>Status:</strong> Approved
                    </p>
                </div>

                <footer className="proposal-footer">
                    AI Tech Consultant
                    <br />
                    Intelligence. Connected. Automated.
                </footer>

            </article>
        </div>
    );
}