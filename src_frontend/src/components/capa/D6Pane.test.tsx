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
        result="抽驗 3 批皆合格"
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
    expect(screen.getByLabelText(/^驗證結果/)).toBeInTheDocument();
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

  const verifyProps = {
    implDate: '', setImplDate: noop, result: '', setResult: noop, verified: false, setVerified: noop,
    interimAction: '', icaStatus: '' as const, setIcaStatus: noop, icaRemovedDate: '', setIcaRemovedDate: noop,
    icaKeepReason: '', setIcaKeepReason: noop, capaId: 42, onSave: noop, saving: false,
  };

  it('未填驗證結果時不可勾選驗證通過', () => {
    const { rerender } = render(<D6Pane {...verifyProps} />);

    expect(screen.getByRole('checkbox', { name: /確認驗證通過/ })).toBeDisabled();
    expect(screen.getByTestId('d6-verify-missing')).toHaveTextContent('勾選前請先填寫：驗證結果');

    rerender(<D6Pane {...verifyProps} result="量測 30 支皆合格" />);
    expect(screen.getByRole('checkbox', { name: /確認驗證通過/ })).toBeEnabled();
    expect(screen.queryByTestId('d6-verify-missing')).not.toBeInTheDocument();
  });

  it('完整 8D 另須實施日期', () => {
    const { rerender } = render(<D6Pane {...verifyProps} result="量測 30 支皆合格" implDateRequired />);

    expect(screen.getByRole('checkbox', { name: /確認驗證通過/ })).toBeDisabled();
    expect(screen.getByTestId('d6-verify-missing')).toHaveTextContent('實施日期');

    rerender(<D6Pane {...verifyProps} result="量測 30 支皆合格" implDate="2026-12-10" implDateRequired />);
    expect(screen.getByRole('checkbox', { name: /確認驗證通過/ })).toBeEnabled();
  });

  it('已勾選但缺驗證結果時提醒補填，且仍可取消勾選', () => {
    const setVerified = vi.fn();
    render(<D6Pane {...verifyProps} verified setVerified={setVerified} />);

    expect(screen.getByTestId('d6-verify-missing')).toHaveTextContent('已勾選驗證通過，請補填：驗證結果');
    expect(screen.queryByText('D6 驗證已通過，可進行 D8 結案。')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('checkbox', { name: /確認驗證通過/ }));
    expect(setVerified).toHaveBeenCalledWith(false);
  });

  it('唯讀時不顯示必填提示', () => {
    render(<D6Pane {...verifyProps} readonly />);

    expect(screen.queryByTestId('d6-verify-missing')).not.toBeInTheDocument();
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
