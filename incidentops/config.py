import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    api_key: str
    database_url: str = 'sqlite:///data/incidents.sqlite3'
    mode: str = 'demo'
    model: str = ''

    def validate(self):
        if len(self.api_key) < 24:
            raise ValueError('APP_API_KEY must be at least 24 characters')
        if self.mode not in ('demo', 'live'):
            raise ValueError('APP_MODE must be demo or live')
        if self.mode == 'live' and (not self.model.startswith('openai/') or not os.getenv('OPENAI_API_KEY')):
            raise ValueError('Live mode requires an openai/ model and OPENAI_API_KEY')
        for name in ('INPUT_USD_PER_MILLION', 'OUTPUT_USD_PER_MILLION'):
            if os.getenv(name) and float(os.environ[name]) < 0:
                raise ValueError('Token prices must be nonnegative')

    @classmethod
    def from_env(cls):
        return cls(api_key=os.getenv('APP_API_KEY', ''),
                   database_url=os.getenv('DATABASE_URL', 'sqlite:///data/incidents.sqlite3'),
                   mode=os.getenv('APP_MODE', 'demo'), model=os.getenv('LLM_MODEL', ''))
