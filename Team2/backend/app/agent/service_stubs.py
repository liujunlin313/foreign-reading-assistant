"""Dependency-injected business tools. Unsupported tools fail closed, never fake success."""
import hashlib, re, json
from datetime import datetime, timezone, timedelta
from sqlalchemy import select, text
from app.core.config import settings
from app.models.entities import (Article, ArticleVersion, Paragraph, Sentence, Vocabulary, VocabularySource,
    ReadingProgress, AIAnalysis, KnowledgeNote, StudyRecord)
from app.services.analysis import AnalysisService

def build_services(db, deepseek=None):
    user_id=settings.default_user_id
    analyzer = AnalysisService(db, deepseek) if deepseek is not None else None
    def _article(article_id):
        a=db.scalar(select(Article).where(Article.id==article_id, Article.user_id==user_id))
        if not a: raise ValueError('文章不存在或无权访问')
        return a
    def _version(article):
        v=db.get(ArticleVersion,article.current_version_id)
        if not v: raise ValueError('文章正文版本不存在')
        return v
    def search_articles(query,category=None,difficulty_min=None,difficulty_max=None,limit=5):
        ids=[]
        try:
            ids=[r[0] for r in db.execute(text("SELECT article_id FROM paragraph_fts WHERE paragraph_fts MATCH :q LIMIT :lim"), {'q':query,'lim':limit}).all()]
        except Exception: pass
        stmt=select(Article).where(Article.user_id==user_id,Article.status=='ready',Article.is_archived.is_(False))
        if ids: stmt=stmt.where((Article.id.in_(ids)) | Article.title.ilike(f'%{query}%'))
        else: stmt=stmt.where(Article.title.ilike(f'%{query}%'))
        if category: stmt=stmt.where(Article.category==category)
        if difficulty_min is not None: stmt=stmt.where(Article.difficulty_level>=difficulty_min)
        if difficulty_max is not None: stmt=stmt.where(Article.difficulty_level<=difficulty_max)
        rows=db.scalars(stmt.order_by(Article.created_at.desc()).limit(limit)).all()
        return {'articles':[{'id':a.id,'title':a.title,'source_url':a.source_url,'category':a.category,'difficulty_level':a.difficulty_level} for a in rows],'total':len(rows)}
    def get_article_content(article_id):
        a=_article(article_id); v=_version(a)
        ps=db.scalars(select(Paragraph).where(Paragraph.version_id==v.id).order_by(Paragraph.paragraph_index)).all()
        return {'article_id':a.id,'version_id':v.id,'title':a.title,'source_url':a.source_url,'paragraphs':[{'id':p.id,'paragraph_index':p.paragraph_index,'content':p.content,'char_start':p.char_start,'char_end':p.char_end} for p in ps]}
    def evaluate_difficulty(article_id):
        a=_article(article_id); v=_version(a); words=re.findall(r"[A-Za-z]+(?:['-][A-Za-z]+)?",v.plain_text)
        sentences=re.split(r'(?<=[.!?])\s+',v.plain_text.strip()) if v.plain_text.strip() else []
        avg=len(words)/max(len(sentences),1); long=sum(len(w)>=9 for w in words)/max(len(words),1)
        score=min(100,round(avg*2.0+long*100+len(words)/30,1)); level=max(1,min(5,round(score/20)+1))
        detail={'score':score,'average_sentence_words':round(avg,2),'long_word_ratio':round(long,3),'word_count':len(words),'method':'transparent_heuristic_v1'}
        a.difficulty_level=level; a.difficulty_detail=detail; db.commit()
        return {'article_id':a.id,'difficulty_level':level,'components':detail,'note':'项目内部启发式估算，不代表官方考试难度认证'}
    async def _analysis(kind,system_prompt,prompt,input_text,context=''):
        if deepseek is None: raise RuntimeError('DeepSeek 分析客户端未配置')
        messages=[{'role':'system','content':system_prompt+'\n只依据给定文本分析；不确定时明确说明。输出 JSON 对象，不要输出 Markdown。'}, {'role':'user','content':json.dumps({'task':prompt,'text':input_text,'context':context},ensure_ascii=False)}]
        data=await deepseek.chat(messages)
        content=data['choices'][0]['message'].get('content') or ''
        try: result=json.loads(content)
        except json.JSONDecodeError:
            match=re.search(r'\{.*\}',content,re.S)
            if not match: raise ValueError('模型未返回可解析的 JSON 对象')
            result=json.loads(match.group(0))
        if not isinstance(result,dict): raise ValueError('模型分析结果必须是 JSON 对象')
        return result
    async def explain_word(term,context,target_exam=None):
        result=await _analysis('word','你是英语外刊精读教师。','解释词义、词性、语境判断依据、搭配和考试关联。',term,context+'\n目标：'+str(target_exam or '通用'))
        return {'term':term,'analysis':result,'model':deepseek.model}
    async def analyze_sentence(sentence,context=None):
        result=await _analysis('sentence','你是英语句法分析教师。','解析主干、从句、修饰关系、翻译与难点。',sentence,context or '')
        return {'sentence':sentence,'analysis':result,'model':deepseek.model}
    async def analyze_paragraph(paragraph,previous_context=None,next_context=None):
        ctx='前文：'+str(previous_context or '')+'\n后文：'+str(next_context or '')
        result=await _analysis('paragraph','你是英语篇章分析教师。','分析主旨、论证逻辑、段落功能和关键词。',paragraph,ctx)
        return {'paragraph':paragraph,'analysis':result,'model':deepseek.model}
    def add_vocabulary(term,context_text,article_id,version_id,sentence_id=None,contextual_meaning=None):
        a=_article(article_id)
        if version_id != a.current_version_id and db.get(ArticleVersion,version_id) is None: raise ValueError('文章版本不存在')
        v=db.get(ArticleVersion,version_id)
        if v.article_id != article_id: raise ValueError('文章版本与文章 ID 不匹配')
        normalized=term.strip().lower()
        item=db.scalar(select(Vocabulary).where(Vocabulary.user_id==user_id,Vocabulary.normalized_term==normalized))
        if item is None: item=Vocabulary(user_id=user_id,term=term.strip(),normalized_term=normalized); db.add(item); db.flush()
        if sentence_id:
            sent=db.get(Sentence,sentence_id)
            if not sent: raise ValueError('来源句不存在')
            para=db.get(Paragraph,sent.paragraph_id)
            if para.version_id != version_id: raise ValueError('来源句不属于指定文章版本')
        source=VocabularySource(vocabulary_id=item.id,article_id=article_id,version_id=version_id,sentence_id=sentence_id,context_text=context_text,contextual_meaning=contextual_meaning)
        db.add(source); db.add(StudyRecord(user_id=user_id,article_id=article_id,event_type='vocabulary_added',reference_id=item.id,metadata_json={'term':term}))
        db.commit(); return {'vocabulary_id':item.id,'term':item.term,'source_id':source.id,'persisted':True}
    def get_vocabulary(term):
        rows=db.scalars(select(Vocabulary).where(Vocabulary.user_id==user_id,Vocabulary.normalized_term==term.strip().lower())).all()
        return {'items':[{'id':x.id,'term':x.term,'mastery_level':x.mastery_level,'status':x.status} for x in rows]}
    def search_knowledge(query,limit=8):
        # FTS5 query is parameterized. Fall back to LIKE only if FTS query syntax is invalid.
        try:
            rows=db.execute(text('SELECT paragraph_id, article_id, version_id, content, bm25(paragraph_fts) AS rank FROM paragraph_fts WHERE paragraph_fts MATCH :q ORDER BY rank LIMIT :lim'),{'q':query,'lim':limit}).mappings().all()
        except Exception:
            rows=[]
        if not rows:
            rows=db.execute(select(Paragraph.id.label('paragraph_id'),Article.id.label('article_id'),Paragraph.version_id,Paragraph.content).join(ArticleVersion,Paragraph.version_id==ArticleVersion.id).join(Article,Article.id==ArticleVersion.article_id).where(Article.user_id==user_id,Paragraph.content.ilike(f'%{query}%')).limit(limit)).mappings().all()
        out=[]
        for r in rows:
            a=db.scalar(select(Article).where(Article.id==r['article_id'],Article.user_id==user_id))
            if a: out.append({'article_id':a.id,'title':a.title,'paragraph_id':r['paragraph_id'],'version_id':r['version_id'],'quote':r['content'][:700]})
        return {'results':out,'total':len(out)}
    def save_reading_progress(article_id,version_id,paragraph_id=None,reading_percent=0,analysis_percent=0):
        a=_article(article_id); v=db.get(ArticleVersion,version_id)
        if not v or v.article_id!=a.id: raise ValueError('文章版本不匹配')
        if paragraph_id:
            p=db.get(Paragraph,paragraph_id)
            if not p or p.version_id!=version_id: raise ValueError('段落不属于指定版本')
        item=db.scalar(select(ReadingProgress).where(ReadingProgress.user_id==user_id,ReadingProgress.article_id==article_id))
        if item is None: item=ReadingProgress(user_id=user_id,article_id=article_id,version_id=version_id); db.add(item)
        item.version_id=version_id; item.current_paragraph_id=paragraph_id; item.reading_percent=reading_percent; item.analysis_percent=analysis_percent
        db.add(StudyRecord(user_id=user_id,article_id=article_id,event_type='reading_progress_updated',metadata_json={'reading_percent':reading_percent,'analysis_percent':analysis_percent}))
        db.commit(); return {'progress_id':item.id,'persisted':True,'reading_percent':item.reading_percent,'analysis_percent':item.analysis_percent}
    def get_due_reviews(limit=20):
        now=datetime.now(timezone.utc); rows=db.scalars(select(Vocabulary).where(Vocabulary.user_id==user_id,Vocabulary.next_review_at.is_not(None),Vocabulary.next_review_at<=now).order_by(Vocabulary.next_review_at).limit(limit)).all()
        return {'items':[{'id':v.id,'term':v.term,'next_review_at':v.next_review_at.isoformat()} for v in rows],'total':len(rows)}
    def save_knowledge_note(title,article_id=None,note_type='general',content=None):
        if article_id: _article(article_id)
        note=KnowledgeNote(user_id=user_id,article_id=article_id,title=title,note_type=note_type,content_json=content or {})
        db.add(note); db.commit(); return {'note_id':note.id,'persisted':True}
    def summarize_article(article_id):
        a=_article(article_id); v=_version(a)
        return _analysis('article','你是英语外刊精读教师。','概括文章主旨、论点和结论。',v.plain_text,a.title)
    def extract_outline(article_id):
        a=_article(article_id); v=_version(a)
        return _analysis('outline','你是英语篇章结构分析教师。','提取文章层级大纲和各部分作用。',v.plain_text,a.title)
    def unavailable(name):
        def handler(**kwargs): raise RuntimeError(f'{name} 尚未接入真实业务实现；系统拒绝返回虚构结果')
        return handler
    if analyzer is not None:
        async def explain_word(term, context, target_exam=None, sentence=None):
            # Keep the quoted sentence distinct from any wider context supplied by the Agent.
            return await analyzer.explain_word(term, sentence or context, context, target_exam or "INTEREST")
        async def analyze_sentence(sentence, context=None):
            return await analyzer.analyze_sentence(sentence, context)
        async def analyze_paragraph(paragraph, previous_context=None, next_context=None):
            return await analyzer.analyze_paragraph(paragraph, previous_context, next_context)
        async def summarize_article(article_id):
            return await analyzer.summarize_article(article_id)
    return {'search_articles':search_articles,'get_article_content':get_article_content,'evaluate_difficulty':evaluate_difficulty,
      'explain_word':explain_word,'analyze_sentence':analyze_sentence,'analyze_paragraph':analyze_paragraph,
      'add_vocabulary':add_vocabulary,'get_vocabulary':get_vocabulary,'search_knowledge':search_knowledge,
      'save_reading_progress':save_reading_progress,'get_due_reviews':get_due_reviews,'save_knowledge_note':save_knowledge_note,
      'summarize_article':summarize_article,'extract_outline':extract_outline}
