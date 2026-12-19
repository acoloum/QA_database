import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import D2Pane from './D2Pane';

vi.mock('../common/AttachmentList', () => ({
  default: ({ dStep }: { dStep: string }) => <div>附件列表 {dStep}</div>,
}));

vi.mock('../common/AttachmentUploader', () => ({
  default: ({ dStep }: { dStep: string }) => <div>附件上傳 {dStep}</div>,
}));

const noop = () => undefined;

describe('D2Pane', () => {
  it('渲染 5W2H 欄位與 D2 附件區', () => {
    render(
      <D2Pane
        what=""
        setWhat={noop}
        where=""
        setWhere={noop}
        when=""
        setWhen={noop}
        who=""
        setWho={noop}
        why=""
        setWhy={noop}
        how=""
        setHow={noop}
        howMany=""
        setHowMany={noop}
        capaId={42}
        onSave={noop}
        saving={false}
      />,
    );

    expect(screen.getByLabelText('What（是什麼）')).toBeInTheDocument();
    expect(screen.getByLabelText('How Many（數量）')).toBeInTheDocument();
    expect(screen.getByText('附件列表 D2')).toBeInTheDocument();
    expect(screen.getByText('附件上傳 D2')).toBeInTheDocument();
  });

  it('簡化流程只顯示問題描述與數量，其他 5W2H 可展開', () => {
    render(
      <D2Pane
        what="外徑超差" setWhat={noop} where="進料" setWhere={noop} when="" setWhen={noop}
        who="供應商" setWho={noop} why="" setWhy={noop} how="" setHow={noop}
        howMany="2 / 10 支" setHowMany={noop}
        simplified capaId={42} onSave={noop} saving={false}
      />,
    );

    expect(screen.getByLabelText('問題描述')).toHaveValue('外徑超差');
    expect(screen.getByLabelText('數量')).toHaveValue('2 / 10 支');
    expect(screen.queryByLabelText('Where（在哪裡）')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /顯示其他 5W2H 欄位（已填 2 項）/ }));
    expect(screen.getByLabelText('Where（在哪裡）')).toHaveValue('進料');
  });

  it('完整 8D 顯示 D0 症狀參考，What 留空時可一鍵帶入', () => {
    const setWhat = vi.fn();
    render(
      <D2Pane
        what="" setWhat={setWhat} where="" setWhere={noop} when="" setWhen={noop}
        who="" setWho={noop} why="" setWhy={noop} how="" setHow={noop}
        howMany="" setHowMany={noop}
        symptom="外徑超差" capaId={42} onSave={noop} saving={false}
      />,
    );

    expect(screen.getByText('外徑超差')).toBeInTheDocument();
    expect(screen.getByLabelText('What（是什麼）')).toHaveAttribute('placeholder', expect.stringContaining('留空即沿用 D0 症狀'));
    expect(screen.getByLabelText('Why（為何是問題）')).toHaveAttribute('placeholder', expect.stringContaining('原因分析請填 D4'));

    fireEvent.click(screen.getByRole('button', { name: '帶入 D0 症狀' }));
    expect(setWhat).toHaveBeenCalledWith('外徑超差');
  });

  it('What 已填寫或唯讀時不顯示帶入按鈕', () => {
    const props = {
      setWhat: noop, where: '', setWhere: noop, when: '', setWhen: noop, who: '', setWho: noop,
      why: '', setWhy: noop, how: '', setHow: noop, howMany: '', setHowMany: noop,
      symptom: '外徑超差', capaId: 42, onSave: noop, saving: false,
    };
    const { rerender } = render(<D2Pane {...props} what="外徑 Ø25.3" />);
    expect(screen.queryByRole('button', { name: '帶入 D0 症狀' })).not.toBeInTheDocument();

    rerender(<D2Pane {...props} what="" readonly />);
    expect(screen.queryByRole('button', { name: '帶入 D0 症狀' })).not.toBeInTheDocument();
  });
});
