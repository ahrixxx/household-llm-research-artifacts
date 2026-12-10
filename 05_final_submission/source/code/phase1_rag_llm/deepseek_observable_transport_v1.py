"""Observable DeepSeek transport; request generation semantics unchanged."""
import phase1_llm_v1 as old


class TransportFailure(RuntimeError):
    def __init__(self, exc):
        chain=[];current=exc;seen=set()
        while current is not None and id(current) not in seen and len(chain)<5:
            seen.add(id(current));chain.append(type(current).__name__)
            current=current.__cause__ or current.__context__
        code=getattr(exc,'status_code',None)
        self.safe_details=dict(exception_type=type(exc).__name__,
                               http_status=code if type(code) is int else None,
                               cause_types=chain,
                               provider_completion_and_billing='unknown_until_reconciled')
        super().__init__('Provider transport failure; see safe_details')


class DeepSeekTransport(old.DeepSeekTransport):
    """Explicit reasoning settings; provider defaults must not silently choose the experiment."""
    def __init__(self, settings):
        super().__init__(settings)
        if settings.get('thinking_mode') not in ('enabled','disabled'):
            raise ValueError('Choose thinking_mode explicitly before live execution')
        if settings['thinking_mode']=='enabled' and settings.get('reasoning_effort') not in ('low','high','max'):
            raise ValueError('Choose reasoning_effort explicitly')
        if settings['thinking_mode']=='enabled' and settings.get('temperature') is not None:
            raise ValueError('Temperature is ignored in thinking mode; use null')

    def __call__(self, messages):
        if self.client is None:
            from openai import OpenAI
            key=old.os.environ.get('DEEPSEEK_API_KEY')
            if not key: raise RuntimeError('DEEPSEEK_API_KEY is not set')
            self.client=OpenAI(api_key=key,base_url=self.s['base_url'])
        s=self.s
        kwargs=dict(model=s['model'],messages=messages,stream=False,max_tokens=s['max_output_tokens'],
                    extra_body={'thinking':{'type':s['thinking_mode']}})
        if s['thinking_mode']=='enabled':kwargs['reasoning_effort']=s['reasoning_effort']
        if s['temperature'] is not None:kwargs['temperature']=s['temperature']
        if s['response_format']:kwargs['response_format']={'type':s['response_format']}
        try:
            r=self.client.with_options(max_retries=0,timeout=float(s['timeout_seconds'])).chat.completions.create(**kwargs)
        except Exception as exc:
            raise TransportFailure(exc) from None
        choice=r.choices[0] if len(r.choices)==1 else None
        u=r.usage
        return dict(text=choice.message.content if choice else None,model=r.model,request_id=r.id,
                    finish_reason=choice.finish_reason if choice else 'MULTIPLE_CHOICES',
                    input_tokens=getattr(u,'prompt_tokens',None),output_tokens=getattr(u,'completion_tokens',None),
                    cache_hit_tokens=getattr(u,'prompt_cache_hit_tokens',None),cache_miss_tokens=getattr(u,'prompt_cache_miss_tokens',None),
                    reasoning_tokens=getattr(getattr(u,'completion_tokens_details',None),'reasoning_tokens',None),
                    system_fingerprint=getattr(r,'system_fingerprint',None))

