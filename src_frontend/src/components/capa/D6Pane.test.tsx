import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import D6Pane from './D6Pane';

vi.mock('../common/AttachmentList', () => ({
  default: ({ dStep }: { dStep: string }) => <div>附件列表 {dStep}</div>,
}));

vi.mock('../common/AttachmentUploader', () => ({
  default: ({ dStep }: { dStep: string }) => <div>附件上傳 {dStep}</div>,
}));

const noop = () => undefined;

describe('D6Pane', () => {
  it('渲染實施驗證欄位、通過提示與附件區', () => {
    const setVerified = vi.fn();

    render(
      <D6Pane
        implDate=""
        setImplDate={noop}
        result=""
        setResult={noop}
        verified
        setVerified={setVerified}
        interimAction="" icaStatus="" setIcaStatus={noop}
        icaRemovedDate="" setIcaRemovedDate={noop} icaKeepReason="" setIcaKeepReason={noop}
        capaId={42}
        onSave={noop}
        saving={false}
      />,
    );

    expect(screen.getByLabelText('實施日期')).toBeInTheDocument();
    expect(screen.getByLabelText('驗證結果')).toBeInTheDocument();
    expect(screen.getByText('D6 驗證已通過，可進行 D8 結案。')).toBeInTheDocument();
    expect(screen.getByText('附件列表 D6')).toBeInTheDocument();
    expect(screen.getByText('附件上傳 D6')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('checkbox', { name: /確認驗證通過/ }));
    expect(setVerified).toHaveBeenCalledWith(false);
  });

  it('D3 有暫時對策時記錄處置：已解除填日期、持續保留填原因', () => {
    const setIcaStatus = vi.fn();
    const props = {
      implDate: '', setImplDate: noop, result: '', setResult: noop, verified: false, setVerified: noop,
      interimAction: '出貨前全檢', setIcaStatus, icaRemovedDate: '', setIcaRemovedDate: noop,
      icaKeepReason: '', setIcaKeepReason: noop, icaRequired: true, capaId: 42, onSave: noop, saving: false,
    };
    const { rerender } = render(<D6Pane {...props} icaStatus="" />);

    expect(screen.getByText('D3 暫時對策：出貨前全檢')).toBeInTheDocument();
    expect(screen.getByText('（完整 8D 結案前須完成）')).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText('已解除'));
    expect(setIcaStatus).toHaveBeenCalledWith('已解除');

    rerender(<D6Pane {...props} icaStatus="已解除" />);
    expect(screen.getByLabelText('解除日期')).toBeInTheDocument();

    rerender(<D6Pane {...props} icaStatus="持續保留" />);
    expect(screen.getByLabelText('保留原因')).toBeInTheDocument();
    expect(screen.queryByLabelText('解除日期')).not.toBeInTheDocument();
  });

  it('沒有暫時對策時不顯示處置區塊', () => {
    render(
      <D6Pane
        implDate="" setImplDate={noop} result="" setResult={noop} verified={false} setVerified={noop}
        interimAction="" icaStatus="" setIcaStatus={noop}
        icaRemovedDate="" setIcaRemovedDate={noop} icaKeepReason="" setIcaKeepReason={noop}
        capaId={42} onSave={noop} saving={false}
      />,
    );
    expect(screen.queryByText('暫時對策處置')).not.toBeInTheDocument();
  });
});
