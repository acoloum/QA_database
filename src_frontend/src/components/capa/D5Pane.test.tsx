import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import D5Pane from './D5Pane';

const noop = () => undefined;
const baseProps = {
  action: '', setAction: noop, escapeAction: '', setEscapeAction: noop,
  plannedDate: '', setPlannedDate: noop, verifyPlan: '', setVerifyPlan: noop, saving: false,
};

describe('D5Pane', () => {
  it('完整 8D 分列針對發生原因與流出原因的對策並可儲存', () => {
    const onSave = vi.fn();
    const setEscapeAction = vi.fn();

    render(<D5Pane {...baseProps} setEscapeAction={setEscapeAction} onSave={onSave} />);

    expect(screen.getByLabelText('永久對策（針對發生原因）')).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('永久對策（針對流出原因）'), { target: { value: '首件加量外徑' } });
    expect(setEscapeAction).toHaveBeenCalledWith('首件加量外徑');
    expect(screen.getByLabelText('預計實施日')).toBeInTheDocument();
    expect(screen.getByLabelText('驗證計畫')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '儲存此步驟' }));
    expect(onSave).toHaveBeenCalled();
  });

  it('簡化流程只有一個永久對策欄位', () => {
    render(<D5Pane {...baseProps} simplified onSave={noop} />);

    expect(screen.getByLabelText('永久對策內容')).toBeInTheDocument();
    expect(screen.queryByLabelText('永久對策（針對流出原因）')).not.toBeInTheDocument();
  });
});
