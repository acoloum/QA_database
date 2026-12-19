import { Button, Form, Table } from 'react-bootstrap';

import {
    containmentTotals,
    newContainmentRow,
    type ContainmentDraftRow,
} from './capaContainment';

interface ContainmentTableProps {
    rows: ContainmentDraftRow[];
    onChange: (rows: ContainmentDraftRow[]) => void;
    readonly?: boolean;
}

type QtyKey = 'suspect' | 'inspected' | 'ng';
const QTY_COLUMNS: { key: QtyKey; label: string }[] = [
    { key: 'suspect', label: '可疑數量' },
    { key: 'inspected', label: '已檢數量' },
    { key: 'ng', label: '不良數量' },
];

/** D3 各地點圍堵數量：可疑／已檢／不良與處置，底部顯示合計與不良率 */
const ContainmentTable = ({ rows, onChange, readonly }: ContainmentTableProps) => {
    const update = (index: number, patch: Partial<ContainmentDraftRow>) =>
        onChange(rows.map((r, i) => (i === index ? { ...r, ...patch } : r)));
    const remove = (index: number) => onChange(rows.filter((_, i) => i !== index));
    const totals = containmentTotals(rows);
    const rowName = (r: ContainmentDraftRow, i: number) => r.location.trim() || `第 ${i + 1} 列`;

    return (
        <div className="table-responsive">
            <Table size="sm" bordered className="align-middle mb-2">
                <thead className="table-light small">
                    <tr>
                        <th style={{ minWidth: 120 }}>地點</th>
                        {QTY_COLUMNS.map(c => <th key={c.key} style={{ width: 110 }}>{c.label}</th>)}
                        <th style={{ minWidth: 140 }}>處置</th>
                        {!readonly && <th style={{ width: 40 }} />}
                    </tr>
                </thead>
                <tbody>
                    {rows.map((r, i) => (
                        <tr key={i}>
                            <td>
                                <Form.Control
                                    size="sm" value={r.location} disabled={readonly}
                                    aria-label={`第 ${i + 1} 列地點`} placeholder="地點"
                                    onChange={e => update(i, { location: e.target.value })}
                                />
                            </td>
                            {QTY_COLUMNS.map(c => (
                                <td key={c.key}>
                                    <Form.Control
                                        size="sm" type="number" min={0} step={1}
                                        value={r[c.key]} disabled={readonly}
                                        aria-label={`${rowName(r, i)} ${c.label}`}
                                        onChange={e => update(i, { [c.key]: e.target.value })}
                                    />
                                </td>
                            ))}
                            <td>
                                <Form.Control
                                    size="sm" value={r.disposition} disabled={readonly}
                                    aria-label={`${rowName(r, i)} 處置`} placeholder="隔離、重工、報廢…"
                                    onChange={e => update(i, { disposition: e.target.value })}
                                />
                            </td>
                            {!readonly && (
                                <td className="text-center">
                                    <Button
                                        variant="link" size="sm" className="text-danger p-0"
                                        aria-label={`移除${rowName(r, i)}`} onClick={() => remove(i)}
                                    >
                                        <i className="bi bi-x-lg" />
                                    </Button>
                                </td>
                            )}
                        </tr>
                    ))}
                </tbody>
                <tfoot className="small">
                    <tr>
                        <td className="fw-semibold">合計</td>
                        <td />
                        <td data-testid="containment-total-inspected">{totals.inspected}</td>
                        <td data-testid="containment-total-ng">{totals.ng}</td>
                        <td colSpan={readonly ? 1 : 2} className="text-muted">
                            {totals.rate == null ? '不良率 —' : `不良率 ${totals.rate.toFixed(1)}%`}
                        </td>
                    </tr>
                </tfoot>
            </Table>
            {!readonly && (
                <Button
                    variant="outline-secondary" size="sm"
                    onClick={() => onChange([...rows, newContainmentRow()])}
                >
                    <i className="bi bi-plus-lg me-1" />新增地點
                </Button>
            )}
        </div>
    );
};

export default ContainmentTable;
