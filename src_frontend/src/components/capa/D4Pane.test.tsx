import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import D4Pane from './D4Pane';

const noop = () => undefined;

describe('D4Pane', () => {
  it('渲染 5 Why 分析並可儲存', () => {
    const onSave = vi.fn();

    render(
      <D4Pane
        tool="5why"
        setTool={noop}
        fiveWhy={[{ why: '為什麼發生', answer: '原因一' }]}
        setFiveWhy={noop}
        fishbone={{}}
        setFishbone={noop}
        rootCause="根本原因"
        setRootCause={noop}
        escapeCause="" setEscapeCause={noop}
        onSave={onSave}
        saving={false}
      />,
    );

    expect(screen.getByRole('radio', { name: '5 Why' })).toBeChecked();
    expect(screen.getByText('Why 1')).toBeInTheDocument();
    expect(screen.getByDisplayValue('根本原因')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '儲存此步驟' }));
    expect(onSave).toHaveBeenCalled();
  });

  it('切換魚骨圖工具時顯示 6M 編輯區', () => {
    const setTool = vi.fn();

    render(
      <D4Pane
        tool="fishbone"
        setTool={setTool}
        fiveWhy={[]}
        setFiveWhy={noop}
        fishbone={{ man: ['人員訓練不足'] }}
        setFishbone={noop}
        rootCause=""
        setRootCause={noop}
        escapeCause="" setEscapeCause={noop}
        onSave={noop}
        saving={false}
      />,
    );

    expect(screen.getByRole('radio', { name: '魚骨圖（6M）' })).toBeChecked();
    expect(screen.getByText('人員（Man）')).toBeInTheDocument();
    expect(screen.getByDisplayValue('人員訓練不足')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('radio', { name: '5 Why' }));
    expect(setTool).toHaveBeenCalledWith('5why');
  });

  it('簡化流程先填根本原因，分析工具選填收合', () => {
    const setTool = vi.fn();
    render(
      <D4Pane
        tool="5why" setTool={setTool} fiveWhy={[]} setFiveWhy={noop}
        fishbone={{}} setFishbone={noop} rootCause="刀具磨耗" setRootCause={noop}
        escapeCause="" setEscapeCause={noop}
        simplified onSave={noop} saving={false}
      />,
    );

    expect(screen.getByLabelText('根本原因')).toHaveValue('刀具磨耗');
    expect(screen.queryByText('Why 1')).not.toBeInTheDocument();
    expect(screen.queryByRole('radio', { name: '魚骨圖（6M）' })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /原因分析工具（選填）/ }));
    expect(screen.getByText('Why 1')).toBeInTheDocument();
    // 簡化流程也能選魚骨圖
    fireEvent.click(screen.getByRole('radio', { name: '魚骨圖（6M）' }));
    expect(setTool).toHaveBeenCalledWith('fishbone');
  });

  it('簡化流程已有 5 Why 內容時預設展開', () => {
    render(
      <D4Pane
        tool="5why" setTool={noop} fiveWhy={[{ why: '為何超差', answer: '刀具磨耗' }]} setFiveWhy={noop}
        fishbone={{}} setFishbone={noop} rootCause="" setRootCause={noop}
        escapeCause="" setEscapeCause={noop}
        simplified onSave={noop} saving={false}
      />,
    );

    expect(screen.getByText('Why 1')).toBeInTheDocument();
  });

  it('簡化流程已有魚骨圖內容時預設展開', () => {
    render(
      <D4Pane
        tool="fishbone" setTool={noop} fiveWhy={[]} setFiveWhy={noop}
        fishbone={{ man: ['人員訓練不足'] }} setFishbone={noop} rootCause="" setRootCause={noop}
        escapeCause="" setEscapeCause={noop}
        simplified onSave={noop} saving={false}
      />,
    );

    expect(screen.getByLabelText('根本原因')).toBeInTheDocument();
    expect(screen.getByDisplayValue('人員訓練不足')).toBeInTheDocument();
  });

  it('完整 8D 分列發生原因與流出原因，簡化流程只有根本原因', () => {
    const setEscapeCause = vi.fn();
    const props = {
      tool: '5why', setTool: noop, fiveWhy: [], setFiveWhy: noop, fishbone: {}, setFishbone: noop,
      rootCause: '刀具磨耗', setRootCause: noop, escapeCause: '', setEscapeCause, onSave: noop, saving: false,
    };
    const { rerender } = render(<D4Pane {...props} />);

    expect(screen.getByLabelText('發生原因')).toHaveValue('刀具磨耗');
    fireEvent.change(screen.getByLabelText('流出原因'), { target: { value: '首件未量測' } });
    expect(setEscapeCause).toHaveBeenCalledWith('首件未量測');

    rerender(<D4Pane {...props} simplified />);
    expect(screen.getByLabelText('根本原因')).toBeInTheDocument();
    expect(screen.queryByLabelText('流出原因')).not.toBeInTheDocument();
  });
});
