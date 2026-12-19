import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import D3Pane from './D3Pane';
import { toContainmentDraft } from './capaContainment';

vi.mock('../common/AttachmentList', () => ({
  default: ({ dStep }: { dStep: string }) => <div>附件列表 {dStep}</div>,
}));

vi.mock('../common/AttachmentUploader', () => ({
  default: ({ dStep }: { dStep: string }) => <div>附件上傳 {dStep}</div>,
}));

const noop = () => undefined;

describe('D3Pane', () => {
  it('渲染暫時對策欄位、附件區並可儲存', () => {
    const onSave = vi.fn();

    render(
      <D3Pane
        action=""
        setAction={noop}
        effectiveDate=""
        setEffectiveDate={noop}
        verification=""
        setVerification={noop}
        notRequired={false}
        setNotRequired={noop}
        containment={[]} setContainment={noop}
        capaId={42}
        onSave={onSave}
        saving={false}
      />,
    );

    expect(screen.getByLabelText('暫時對策內容')).toBeInTheDocument();
    expect(screen.getByLabelText('生效日期')).toBeInTheDocument();
    expect(screen.getByLabelText('有效性驗證')).toBeInTheDocument();
    expect(screen.getByText('附件列表 D3')).toBeInTheDocument();
    expect(screen.getByText('附件上傳 D3')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '儲存此步驟' }));
    expect(onSave).toHaveBeenCalled();
  });

  it('完整 8D 不顯示「不需暫時對策」開關', () => {
    render(
      <D3Pane
        action="" setAction={noop} effectiveDate="" setEffectiveDate={noop}
        verification="" setVerification={noop} notRequired={false} setNotRequired={noop}
        containment={[]} setContainment={noop}
        capaId={42} onSave={noop} saving={false}
      />,
    );

    expect(screen.queryByLabelText('不需暫時對策')).not.toBeInTheDocument();
  });

  it('簡化流程勾選不需暫時對策後只保留說明欄', () => {
    const setNotRequired = vi.fn();
    const { rerender } = render(
      <D3Pane
        action="" setAction={noop} effectiveDate="" setEffectiveDate={noop}
        verification="" setVerification={noop} notRequired={false} setNotRequired={setNotRequired}
        containment={[]} setContainment={noop}
        simplified capaId={42} onSave={noop} saving={false}
      />,
    );

    fireEvent.click(screen.getByLabelText('不需暫時對策'));
    expect(setNotRequired).toHaveBeenCalledWith(true);

    rerender(
      <D3Pane
        action="" setAction={noop} effectiveDate="" setEffectiveDate={noop}
        verification="" setVerification={noop} notRequired setNotRequired={setNotRequired}
        containment={[]} setContainment={noop}
        simplified capaId={42} onSave={noop} saving={false}
      />,
    );

    expect(screen.getByLabelText('說明（選填）')).toBeInTheDocument();
    expect(screen.queryByLabelText('生效日期')).not.toBeInTheDocument();
    expect(screen.queryByLabelText('有效性驗證')).not.toBeInTheDocument();
  });

  it('完整 8D 顯示圍堵數量表並計算合計與不良率', () => {
    const setContainment = vi.fn();
    const rows = toContainmentDraft([
      { location: '廠內庫存', suspect_qty: 600, inspected_qty: 600, ng_qty: 60, disposition: '隔離' },
    ]);
    render(
      <D3Pane
        action="全檢" setAction={noop} effectiveDate="" setEffectiveDate={noop}
        verification="" setVerification={noop} notRequired={false} setNotRequired={noop}
        containment={rows} setContainment={setContainment}
        capaId={42} onSave={noop} saving={false}
      />,
    );

    expect(screen.getByLabelText('廠內庫存 已檢數量')).toHaveValue(600);
    expect(screen.getByLabelText('客戶端 不良數量')).toBeInTheDocument();   // 預設地點
    expect(screen.getByTestId('containment-total-inspected')).toHaveTextContent('600');
    expect(screen.getByText('不良率 10.0%')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('客戶端 已檢數量'), { target: { value: '40' } });
    expect(setContainment).toHaveBeenLastCalledWith(
      expect.arrayContaining([expect.objectContaining({ location: '客戶端', inspected: '40' })]),
    );

    fireEvent.click(screen.getByRole('button', { name: '新增地點' }));
    expect(setContainment).toHaveBeenLastCalledWith(rows.concat([expect.objectContaining({ location: '' })]));
  });

  it('簡化流程的圍堵數量預設收合，可展開', () => {
    render(
      <D3Pane
        action="全檢" setAction={noop} effectiveDate="" setEffectiveDate={noop}
        verification="" setVerification={noop} notRequired={false} setNotRequired={noop}
        containment={toContainmentDraft([])} setContainment={noop}
        simplified capaId={42} onSave={noop} saving={false}
      />,
    );

    expect(screen.queryByLabelText('廠內庫存 已檢數量')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /圍堵數量（選填）/ }));
    expect(screen.getByLabelText('廠內庫存 已檢數量')).toBeInTheDocument();
  });
});
