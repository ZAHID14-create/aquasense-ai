import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  BookOpen,
  Bot,
  ChevronDown,
  ChevronUp,
  MessageSquarePlus,
  Send,
  Trash2,
  User,
} from 'lucide-react';
import {
  deleteConversation,
  fetchConversation,
  fetchKnowledgeStatus,
  listConversations,
  sendChatMessage,
} from '../services/api';
import type {
  ChatCitation,
  ConversationSummary,
  KnowledgeStatus,
  MapSourceItem,
  WaterUseCategoryKey,
} from '../types/map';
import { CATEGORY_LABELS } from '../utils/mapHelpers';

interface AssistantPageProps {
  allSources: MapSourceItem[];
  initialSourceId?: string | null;
}

interface LocalMessage {
  role: 'user' | 'assistant';
  content: string;
  citations?: ChatCitation[];
  insufficient_evidence?: boolean;
  mode?: 'general' | 'selected_source';
}

const SAMPLE_QUESTIONS = [
  'Tell me about Sankey Tank.',
  'Which purification methods are relevant to high fluoride?',
  'What causes high electrical conductivity?',
  'How does activated carbon work?',
  'Explain this source assessment in simple language.',
];

const FOLLOWUP_SUGGESTIONS = [
  'What about its TDS?',
  'Explain its irrigation assessment.',
  'Explain its aquatic-life assessment in simple language.',
];

function renderInlineBold(text: string): React.ReactNode {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return (
        <strong key={idx} className="font-semibold text-slate-900">
          {part.slice(2, -2)}
        </strong>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

function FormattedMessageBody({ content }: { content: string }) {
  const blocks = content.split(/\n{2,}/);
  return (
    <div className="space-y-2.5 leading-relaxed">
      {blocks.map((block, bIdx) => {
        const lines = block.split('\n').map((l) => l.trimEnd());
        if (lines.length >= 2 && lines[0].startsWith('|') && lines[1].startsWith('|---')) {
          const headers = lines[0]
            .split('|')
            .slice(1, -1)
            .map((h) => h.trim());
          const rows = lines
            .slice(2)
            .filter((l) => l.startsWith('|'))
            .map((l) =>
              l
                .split('|')
                .slice(1, -1)
                .map((c) => c.trim())
            );
          return (
            <div key={bIdx} className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
              <table className="min-w-full divide-y divide-slate-200 text-xs">
                <thead className="bg-slate-50 text-left text-slate-600">
                  <tr>
                    {headers.map((h, i) => (
                      <th key={i} className="px-2.5 py-1.5 font-semibold">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {rows.map((r, rIdx) => (
                    <tr key={rIdx}>
                      {r.map((cell, cIdx) => (
                        <td key={cIdx} className={`px-2.5 py-1.5 ${cIdx === 1 ? 'text-right font-mono' : ''}`}>
                          {cell}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }

        if (lines.length === 1 && lines[0].startsWith('### ')) {
          return (
            <h4 key={bIdx} className="text-sm font-bold text-slate-900">
              {lines[0].slice(4)}
            </h4>
          );
        }

        if (lines.every((l) => l.startsWith('- '))) {
          return (
            <ul key={bIdx} className="list-disc space-y-1 pl-4">
              {lines.map((l, i) => (
                <li key={i}>{renderInlineBold(l.slice(2))}</li>
              ))}
            </ul>
          );
        }

        return (
          <div key={bIdx} className="space-y-1">
            {lines.map((l, i) => (
              <p key={i}>{renderInlineBold(l)}</p>
            ))}
          </div>
        );
      })}
    </div>
  );
}

export const AssistantPage: React.FC<AssistantPageProps> = ({
  allSources,
  initialSourceId,
}) => {
  const [mode, setMode] = useState<'general' | 'selected_source'>(
    initialSourceId ? 'selected_source' : 'general'
  );
  const [districtFilter, setDistrictFilter] = useState<string>(() => {
    if (initialSourceId) {
      return allSources.find((s) => s.source_id === initialSourceId)?.district ?? '';
    }
    return '';
  });
  const [selectedSourceId, setSelectedSourceId] = useState<string>(
    initialSourceId || (allSources[0]?.source_id ?? '')
  );
  const [category, setCategory] = useState<WaterUseCategoryKey>('drinking_water');

  const [conversationId, setConversationId] = useState<string | null>(null);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [knowledgeStatus, setKnowledgeStatus] = useState<KnowledgeStatus | null>(null);
  const [messages, setMessages] = useState<LocalMessage[]>([]);
  const [input, setInput] = useState<string>('');
  const [sending, setSending] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedCitations, setExpandedCitations] = useState<Record<number, boolean>>({});
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    fetchKnowledgeStatus().then(setKnowledgeStatus).catch(() => {});
    listConversations().then(setConversations).catch(() => {});
  }, []);

  useEffect(() => {
    if (!initialSourceId) return;
    setSelectedSourceId(initialSourceId);
    const match = allSources.find((s) => s.source_id === initialSourceId);
    if (match) setDistrictFilter(match.district);
  }, [initialSourceId]);

  useEffect(() => {
    if (allSources.length === 0) return;
    setSelectedSourceId((prev) => {
      if (prev && allSources.some((s) => s.source_id === prev)) return prev;
      return allSources[0].source_id;
    });
  }, [allSources]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView?.({ behavior: 'smooth' });
  }, [messages, sending]);

  const districts = useMemo(
    () => Array.from(new Set(allSources.map((s) => s.district))).sort(),
    [allSources]
  );

  const filteredSources = useMemo(() => {
    const list = districtFilter ? allSources.filter((s) => s.district === districtFilter) : [...allSources];
    return list.sort((a, b) => a.station.localeCompare(b.station));
  }, [allSources, districtFilter]);

  const handleNewConversation = () => {
    setConversationId(null);
    setMessages([]);
    setError(null);
  };

  const handleLoadConversation = async (cid: string) => {
    try {
      const conv = await fetchConversation(cid);
      setConversationId(cid);
      setMessages(
        (conv.messages ?? []).map((m) => ({
          role: m.role,
          content: m.content ?? m.answer ?? '',
          citations: m.citations,
          insufficient_evidence: m.insufficient_evidence,
          mode: m.mode,
        }))
      );
      setError(null);
    } catch {
      setError('Unable to load conversation history.');
    }
  };

  const handleSend = async (questionText?: string) => {
    const q = (questionText ?? input).trim();
    if (!q || sending) return;
    setError(null);
    setSending(true);
    if (!questionText) setInput('');

    setMessages((prev) => [...prev, { role: 'user', content: q }]);

    try {
      const res = await sendChatMessage({
        conversation_id: conversationId,
        message: q,
        source_id: mode === 'selected_source' ? selectedSourceId : null,
        water_use_category: category,
      });
      setConversationId(res.conversation_id);
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: res.answer,
          citations: res.citations,
          insufficient_evidence: res.insufficient_evidence,
          mode: res.mode,
        },
      ]);
      listConversations().then(setConversations).catch(() => {});
    } catch {
      setError('Failed to get response from AquaSense AI Purification Assistant.');
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
      {/* Left Sidebar: Mode, Source Context & History */}
      <aside className="space-y-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm lg:col-span-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-bold text-slate-900">AI Purification Assistant</h2>
          <button
            type="button"
            onClick={handleNewConversation}
            className="inline-flex items-center gap-1 rounded-lg bg-blue-600 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
          >
            <MessageSquarePlus className="h-3.5 w-3.5" />
            New Chat
          </button>
        </div>

        {knowledgeStatus && (
          <div className="rounded-lg bg-slate-50 p-2.5 text-[11px] text-slate-600">
            <div>
              <strong>RAG Index:</strong> v{knowledgeStatus.index_version} ({knowledgeStatus.indexed_records_count} records)
            </div>
            <div>
              <strong>Purification CSV:</strong> v{knowledgeStatus.purification_dataset_version} &bull;{' '}
              <strong>Embedder:</strong> {knowledgeStatus.embedding_model_version}
            </div>
          </div>
        )}

        {/* Mode Selector */}
        <div className="space-y-2 text-xs">
          <label className="block font-medium text-slate-700">Assistant Mode</label>
          <div className="grid grid-cols-2 gap-1.5 rounded-lg bg-slate-100 p-1">
            <button
              type="button"
              onClick={() => setMode('general')}
              className={`rounded-md py-1.5 font-medium ${
                mode === 'general' ? 'bg-white text-blue-700 shadow-sm' : 'text-slate-600'
              }`}
            >
              General Knowledge
            </button>
            <button
              type="button"
              onClick={() => setMode('selected_source')}
              className={`rounded-md py-1.5 font-medium ${
                mode === 'selected_source' ? 'bg-white text-blue-700 shadow-sm' : 'text-slate-600'
              }`}
            >
              Selected Source
            </button>
          </div>
        </div>

        {mode === 'selected_source' && (
          <div className="space-y-2 text-xs">
            <div>
              <label htmlFor="chat-district-select" className="mb-1 block font-medium text-slate-700">
                District Filter
              </label>
              <select
                id="chat-district-select"
                value={districtFilter}
                onChange={(e) => {
                  const d = e.target.value;
                  setDistrictFilter(d);
                  if (!d) return;
                  const curr = allSources.find((s) => s.source_id === selectedSourceId);
                  if (curr && curr.district === d) return;
                  const first = allSources
                    .filter((s) => s.district === d)
                    .sort((a, b) => a.station.localeCompare(b.station))[0];
                  if (first) setSelectedSourceId(first.source_id);
                }}
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs"
              >
                <option value="">All Districts ({allSources.length})</option>
                {districts.map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="chat-source-select" className="mb-1 block font-medium text-slate-700">
                Water Source Context
              </label>
              <select
                id="chat-source-select"
                value={selectedSourceId}
                onChange={(e) => setSelectedSourceId(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs"
              >
                {filteredSources.map((s) => (
                  <option key={s.source_id} value={s.source_id}>
                    {s.station} ({s.district} - {s.water_type})
                  </option>
                ))}
              </select>
            </div>
          </div>
        )}

        <div className="space-y-1.5 text-xs">
          <label htmlFor="chat-category-select" className="block font-medium text-slate-700">
            Water-Use Category
          </label>
          <select
            id="chat-category-select"
            value={category}
            onChange={(e) => setCategory(e.target.value as WaterUseCategoryKey)}
            className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs"
          >
            {(Object.keys(CATEGORY_LABELS) as WaterUseCategoryKey[]).map((k) => (
              <option key={k} value={k}>
                {CATEGORY_LABELS[k]}
              </option>
            ))}
          </select>
        </div>

        {/* Sample Prompts */}
        <div className="space-y-1.5">
          <div className="text-xs font-medium text-slate-700">Sample Questions</div>
          <div className="flex flex-col gap-1.5">
            {SAMPLE_QUESTIONS.map((sq) => (
              <button
                key={sq}
                type="button"
                onClick={() => handleSend(sq)}
                className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-left text-[11px] text-slate-700 hover:bg-blue-50 hover:text-blue-800"
              >
                {sq}
              </button>
            ))}
          </div>
        </div>

        {/* Conversation History */}
        <div className="space-y-1.5">
          <div className="text-xs font-medium text-slate-700">Recent Conversations ({conversations.length})</div>
          <div className="max-h-[160px] space-y-1 overflow-y-auto">
            {conversations.map((c) => (
              <div
                key={c.conversation_id}
                className={`flex items-center justify-between rounded border px-2 py-1 text-[11px] ${
                  conversationId === c.conversation_id ? 'border-blue-400 bg-blue-50' : 'border-slate-200'
                }`}
              >
                <button
                  type="button"
                  onClick={() => handleLoadConversation(c.conversation_id)}
                  className="truncate text-left text-slate-700 hover:text-blue-700"
                >
                  {c.title} ({c.message_count})
                </button>
                <button
                  type="button"
                  aria-label="Delete conversation"
                  onClick={() => {
                    deleteConversation(c.conversation_id).then(() => {
                      setConversations((prev) => prev.filter((x) => x.conversation_id !== c.conversation_id));
                      if (conversationId === c.conversation_id) handleNewConversation();
                    });
                  }}
                  className="text-slate-400 hover:text-red-600"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </div>
            ))}
          </div>
        </div>
      </aside>

      {/* Main Chat Area */}
      <section className="flex h-[680px] flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm lg:col-span-8">
        <div className="flex-1 space-y-4 overflow-y-auto p-4">
          {messages.length === 0 && (
            <div className="flex h-full flex-col items-center justify-center text-center text-slate-500">
              <Bot className="mb-2 h-10 w-10 text-blue-600" />
              <p className="text-sm font-semibold text-slate-800">
                AquaSense AI Purification Assistant
              </p>
              <p className="mt-1 max-w-md text-xs">
                Say hello, ask about any Karnataka monitoring station (e.g. Sankey Tank), explore water-quality concepts, or ask about BIS/FAO/CPCB purification methods.
              </p>
            </div>
          )}

          {messages.map((msg, idx) => (
            <div
              key={idx}
              className={`flex gap-3 ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              <div
                className={`max-w-[85%] rounded-xl px-4 py-3 text-xs ${
                  msg.role === 'user'
                    ? 'bg-blue-600 text-white'
                    : 'border border-slate-200 bg-slate-50 text-slate-800'
                }`}
              >
                <div className="mb-1 flex items-center gap-1.5 font-semibold opacity-80">
                  {msg.role === 'user' ? <User className="h-3.5 w-3.5" /> : <Bot className="h-3.5 w-3.5 text-blue-600" />}
                  <span>{msg.role === 'user' ? 'You' : 'AquaSense Assistant'}</span>
                </div>

                {msg.insufficient_evidence && (
                  <div className="mb-2 flex items-center gap-1.5 rounded bg-amber-100 px-2 py-1 text-amber-900">
                    <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                    <span>Insufficient verified evidence in knowledge base.</span>
                  </div>
                )}

                {msg.role === 'user' ? (
                  <div className="whitespace-pre-wrap leading-relaxed">{msg.content}</div>
                ) : (
                  <FormattedMessageBody content={msg.content} />
                )}

                {msg.citations && msg.citations.length > 0 && (
                  <div className="mt-3 border-t border-slate-200 pt-2">
                    <button
                      type="button"
                      onClick={() =>
                        setExpandedCitations((prev) => ({ ...prev, [idx]: !prev[idx] }))
                      }
                      className="inline-flex items-center gap-1 text-[11px] font-medium text-blue-700 hover:underline"
                    >
                      <BookOpen className="h-3 w-3" />
                      Evidence Citations ({msg.citations.length})
                      {expandedCitations[idx] ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
                    </button>
                    {expandedCitations[idx] && (
                      <div className="mt-2 space-y-1.5">
                        {msg.citations.map((cit) => (
                          <div key={cit.record_id} className="rounded border border-slate-200 bg-white p-2 text-[11px]">
                            <div className="font-semibold text-slate-900">
                              [{cit.record_id}] {cit.parameter} (score: {cit.similarity_score})
                            </div>
                            <div className="text-slate-600">Methods: {cit.treatment_method}</div>
                            <div className="text-slate-500">{cit.excerpt}</div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>
          ))}

          {messages.length > 0 && !sending && messages[messages.length - 1].role === 'assistant' && (
            <div className="flex flex-wrap gap-1.5 pt-1">
              {FOLLOWUP_SUGGESTIONS.map((fs) => (
                <button
                  key={fs}
                  type="button"
                  onClick={() => handleSend(fs)}
                  className="rounded-full border border-blue-200 bg-blue-50 px-2.5 py-1 text-[11px] text-blue-800 hover:bg-blue-100"
                >
                  {fs}
                </button>
              ))}
            </div>
          )}

          {sending && (
            <div className="text-xs text-slate-500">Retrieving verified evidence and generating response...</div>
          )}
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">{error}</div>
          )}
          <div ref={messagesEndRef} />
        </div>

        {/* Input Bar */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleSend();
          }}
          className="flex items-end gap-2 border-t border-slate-200 bg-white p-3"
        >
          <textarea
            rows={1}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                handleSend();
              }
            }}
            placeholder="Ask a question (Enter to send, Shift+Enter for new line)..."
            className="max-h-28 flex-1 resize-none rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={sending || !input.trim()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            <Send className="h-4 w-4" />
            Send
          </button>
        </form>
      </section>
    </div>
  );
};
