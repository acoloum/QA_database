import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import SimplifiedBasicsBar from './SimplifiedBasicsBar';

const noop = () => undefined;
const inspectors = [
  { id: 5, name: '王小明', group: '品保' },
  { id: 6, name: '李小華', group: '製造' },
];

const renderBar = (overrides: Partial<Parameters<typeof SimplifiedBasicsBar>[0]> = {}) =>
  render(
    <SimplifiedBasicsBar
      severity="Minor"
      setSeverity={noop}
      rigor="簡化5D"
      setRigor={noop}
      leader=""
      setLeader={noop}
      deadline=""
      setDeadline={noop}
      inspectors={inspectors}
      onSave={noop}
      saving={false}
      {...overrides}
    />,
  );

describe('SimplifiedBasicsBar', () => {
  it('可指定負責人、切回完整 8D 並儲存', () => {
    const setLeader = vi.fn();
    const setRigor = vi.fn();
    const onSave = vi.fn();
    renderBar({ setLeader, setRigor, onSave });

    expect(screen.getByLabelText('嚴重度')).toHaveValue('Minor');
    expect(screen.getByLabelText('要求結案日')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/負責人/), { target: { value: '5' } });
    expect(setLeader).toHaveBeenCalledWith(5);

    fireEvent.change(screen.getByLabelText('嚴格度'), { target: { value: '完整8D' } });
    expect(setRigor).toHaveBeenCalledWith('完整8D');

    fireEvent.click(screen.getByRole('button', { name: '儲存' }));
    expect(onSave).toHaveBeenCalled();
  });

  it('唯讀時欄位停用且不顯示儲存鈕', () => {
    renderBar({ readonly: true, leader: 6 });

    expect(screen.getByLabelText(/負責人/)).toBeDisabled();
    expect(screen.getByLabelText(/負責人/)).toHaveValue('6');
    expect(screen.queryByRole('button', { name: '儲存' })).not.toBeInTheDocument();
  });
});
