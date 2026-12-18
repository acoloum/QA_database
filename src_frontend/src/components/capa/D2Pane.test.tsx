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
});
