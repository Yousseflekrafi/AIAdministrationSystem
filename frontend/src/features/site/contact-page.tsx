import { zodResolver } from '@hookform/resolvers/zod'
import { CircleCheck, Handshake, LifeBuoy, ShieldCheck } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'
import { z } from 'zod'

import { Button } from '@/components/ui/button'
import { ErrorMessage } from '@/components/ui/error-message'
import { FormField } from '@/components/ui/form-field'
import { Input, NativeSelect, Textarea } from '@/components/ui/input'
import { emailSchema } from '@/features/auth/schemas'

import { CONTACT_TOPICS, type ContactTopic, useSendContact } from './api'
import { Reveal } from './reveal'
import { PageHero, Section } from './section'
import { useList } from './use-list'

const CARD_ICONS = [Handshake, LifeBuoy, ShieldCheck]

function isTopic(value: string | null): value is ContactTopic {
  return CONTACT_TOPICS.includes(value as ContactTopic)
}

export function ContactPage() {
  const { t } = useTranslation()
  const [params] = useSearchParams()
  const cards = useList<{ title: string; body: string }>('site.contact.cards')
  const send = useSendContact()
  const requestedTopic = params.get('topic')

  const schema = z.object({
    name: z.string().trim().min(1, t('auth.required')).max(120),
    email: emailSchema(t),
    company: z.string().trim().max(120),
    topic: z.enum(CONTACT_TOPICS),
    message: z.string().trim().min(10, t('site.contact.messageTooShort')).max(5000),
    website: z.string(),
  })
  type Values = z.infer<typeof schema>
  const defaults: Values = {
    name: '',
    email: '',
    company: '',
    topic: isTopic(requestedTopic) ? requestedTopic : 'sales',
    message: '',
    website: '',
  }
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: defaults })
  const errors = form.formState.errors
  const onSubmit = form.handleSubmit((values) => send.mutate(values))

  return (
    <>
      <PageHero
        eyebrow={t('site.contact.eyebrow')}
        title={t('site.contact.title')}
        subtitle={t('site.contact.subtitle')}
      />
      <Section className="pt-4 md:pt-8">
        <div className="grid gap-8 lg:grid-cols-[1fr_1.4fr]">
          <div className="grid content-start gap-4">
            {cards.map((card, i) => {
              const Icon = CARD_ICONS[i] ?? Handshake
              return (
                <Reveal key={card.title} direction="start" delay={i * 100}>
                  <div className="bg-card flex gap-4 rounded-2xl border p-5">
                    <span className="bg-primary/10 text-primary grid size-11 shrink-0 place-items-center rounded-xl">
                      <Icon className="size-5" />
                    </span>
                    <div>
                      <h2 className="font-semibold">{card.title}</h2>
                      <p className="text-muted-foreground mt-1 text-sm">{card.body}</p>
                    </div>
                  </div>
                </Reveal>
              )
            })}
          </div>

          <Reveal direction="end" delay={120}>
            <div className="bg-card rounded-3xl border p-6 shadow-xs md:p-8">
              {send.isSuccess ? (
                <div className="flex flex-col items-center py-12 text-center" role="status">
                  <CircleCheck className="text-primary site-row mb-4 size-14" />
                  <h2 className="text-xl font-semibold">{t('site.contact.sentTitle')}</h2>
                  <p className="text-muted-foreground mt-2">{t('site.contact.sentBody')}</p>
                  <Button
                    variant="outline"
                    className="mt-6"
                    onClick={() => {
                      form.reset(defaults)
                      send.reset()
                    }}
                  >
                    {t('site.contact.sendAnother')}
                  </Button>
                </div>
              ) : (
                <form onSubmit={onSubmit} className="grid gap-5" noValidate>
                  <ErrorMessage error={send.error} />
                  <div className="grid gap-5 sm:grid-cols-2">
                    <FormField label={t('site.contact.name')} error={errors.name?.message}>
                      <Input autoComplete="name" {...form.register('name')} />
                    </FormField>
                    <FormField label={t('site.contact.email')} error={errors.email?.message}>
                      <Input type="email" autoComplete="email" {...form.register('email')} />
                    </FormField>
                    <FormField
                      label={`${t('site.contact.company')} (${t('common.optional')})`}
                      error={errors.company?.message}
                    >
                      <Input autoComplete="organization" {...form.register('company')} />
                    </FormField>
                    <FormField label={t('site.contact.topic')}>
                      <NativeSelect {...form.register('topic')}>
                        {CONTACT_TOPICS.map((topic) => (
                          <option key={topic} value={topic}>
                            {t(`site.contact.topics.${topic}`)}
                          </option>
                        ))}
                      </NativeSelect>
                    </FormField>
                  </div>
                  <FormField
                    label={t('site.contact.message')}
                    hint={t('site.contact.messageHint')}
                    error={errors.message?.message}
                  >
                    <Textarea rows={6} {...form.register('message')} />
                  </FormField>
                  {/* Honeypot: invisible to people, tempting to bots. */}
                  <div aria-hidden className="absolute -start-[9999px] size-px overflow-hidden">
                    <label>
                      {t('site.contact.honeypot')}
                      <input tabIndex={-1} autoComplete="off" {...form.register('website')} />
                    </label>
                  </div>
                  <Button
                    type="submit"
                    size="lg"
                    loading={send.isPending}
                    className="w-full sm:w-fit"
                  >
                    {send.isPending ? t('site.contact.sending') : t('site.contact.send')}
                  </Button>
                </form>
              )}
            </div>
          </Reveal>
        </div>
      </Section>
    </>
  )
}
