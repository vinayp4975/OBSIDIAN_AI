import type { CustomerDetails } from './types';

export type CardNetwork = 'Visa' | 'Mastercard' | 'Amex' | 'RuPay' | 'Discover' | 'Card';

export function validateCustomerDetails(details: CustomerDetails): {
  valid: boolean;
  errors: Partial<Record<keyof CustomerDetails, string>>;
} {
  const errors: Partial<Record<keyof CustomerDetails, string>> = {};
  const name = details.customerName.trim();
  const email = details.customerEmail.trim();
  const city = details.shippingCity.trim();

  if (name.length < 2 || name.length > 120) {
    errors.customerName = 'Please enter a valid name (2–120 characters).';
  }
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) || email.length < 5 || email.length > 180) {
    errors.customerEmail = 'Please enter a valid email address.';
  }
  if (city.length < 2 || city.length > 100) {
    errors.shippingCity = 'Please enter a valid shipping city (2–100 characters).';
  }

  return {
    valid: Object.keys(errors).length === 0,
    errors,
  };
}

export function validateUpiId(upiId: string): string | null {
  const trimmed = upiId.trim();
  if (!trimmed) {
    return 'UPI ID is required (e.g. alex@novapay).';
  }
  if (!/^[a-zA-Z0-9._-]{2,64}@[a-zA-Z0-9.-]{2,64}$/.test(trimmed)) {
    return 'Enter a valid UPI ID in the format username@bank.';
  }
  return null;
}

export function stripCardDigits(value: string): string {
  return value.replace(/\D/g, '');
}

export function formatCardNumberInput(value: string): string {
  const digits = stripCardDigits(value).slice(0, 19);
  return digits.replace(/(\d{4})(?=\d)/g, '$1 ');
}

export function formatExpiryInput(value: string): string {
  const digits = stripCardDigits(value).slice(0, 4);
  if (digits.length <= 2) return digits;
  return `${digits.slice(0, 2)}/${digits.slice(2)}`;
}

export function detectCardNetwork(cardNumber: string): CardNetwork {
  const digits = stripCardDigits(cardNumber);
  if (!digits) return 'Card';
  if (/^4/.test(digits)) return 'Visa';
  if (/^(5[1-5]|2[2-7])/.test(digits)) return 'Mastercard';
  if (/^3[47]/.test(digits)) return 'Amex';
  if (/^(60|65|81|82)/.test(digits)) return 'RuPay';
  if (/^6011/.test(digits)) return 'Discover';
  return 'Card';
}

export function luhnCheck(digits: string): boolean {
  let sum = 0;
  let shouldDouble = false;
  for (let i = digits.length - 1; i >= 0; i -= 1) {
    let digit = Number(digits[i]);
    if (shouldDouble) {
      digit *= 2;
      if (digit > 9) digit -= 9;
    }
    sum += digit;
    shouldDouble = !shouldDouble;
  }
  return sum % 10 === 0;
}

export function maskCardNumber(digits: string, network: CardNetwork): string {
  const clean = stripCardDigits(digits);
  const last4 = clean.slice(-4).padStart(4, '•');
  return `${network} •••• ${last4}`;
}

export interface CardFormInput {
  holderName: string;
  number: string;
  expiry: string;
  cvv: string;
}

export function validateCardDetails(card: CardFormInput): {
  valid: boolean;
  errors: Partial<Record<keyof CardFormInput, string>>;
} {
  const errors: Partial<Record<keyof CardFormInput, string>> = {};
  const holder = card.holderName.trim();
  const digits = stripCardDigits(card.number);
  const network = detectCardNetwork(digits);

  if (holder.length < 2) {
    errors.holderName = 'Enter the cardholder name.';
  }

  if (digits.length < 13 || digits.length > 19 || !luhnCheck(digits)) {
    errors.number = 'Enter a valid card number.';
  }

  const expiryMatch = /^(\d{2})\/(\d{2})$/.exec(card.expiry.trim());
  if (!expiryMatch) {
    errors.expiry = 'Use MM/YY format.';
  } else {
    const month = Number(expiryMatch[1]);
    const year = 2000 + Number(expiryMatch[2]);
    const now = new Date();
    const currentYear = now.getFullYear();
    const currentMonth = now.getMonth() + 1;

    if (month < 1 || month > 12) {
      errors.expiry = 'Invalid expiry month.';
    } else if (year < currentYear || (year === currentYear && month < currentMonth)) {
      errors.expiry = 'Card has expired.';
    }
  }

  const cvvDigits = stripCardDigits(card.cvv);
  const expectedCvvLen = network === 'Amex' ? 4 : 3;
  if (cvvDigits.length !== expectedCvvLen) {
    errors.cvv = `Enter a ${expectedCvvLen}-digit CVV.`;
  }

  return {
    valid: Object.keys(errors).length === 0,
    errors,
  };
}
